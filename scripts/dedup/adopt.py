"""Apply the reviewed decisions to a fresh ontology for the corrected edition."""

import argparse
import csv
import json
from hashlib import file_digest
from pathlib import Path

import duckdb
from structure import check


def sha(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def attach(db, path, alias):
    path = str(path.resolve()).replace("'", "''")
    db.execute(f"attach '{path}' as {alias} (read_only)")


def refresh(db):
    # The underlying graded vectors and Scripture references did not change.
    # Work similarity depends on those vectors. Author similarity uses the reviewed labels.
    db.execute("""update works w set secondary=(select list(concept order by prob desc,concept)
        from work_concepts where role='secondary' and book_id=w.book_id),
        opponents=(select list(value order by prob desc,value) from work_facets
        where facet='opponent' and book_id=w.book_id),source='review_v3' where book_id in (select id from changed)""")
    for name in ("author_facets", "concept_stats", "author_concepts", "author_similarity", "tag_concepts"):
        db.execute("delete from " + name)
    db.execute("""insert into author_facets select author,facet,value,count(distinct book_id)
        from works join work_facets using(book_id) group by 1,2,3""")
    db.execute("""insert into concept_stats select k.concept,k.branch,
        count(distinct wc.book_id) filter(where wc.role='primary'),count(distinct wc.book_id),
        coalesce(sum(w.words) filter(where wc.role='primary'),0),count(distinct w.author)
        from concepts k left join work_concepts wc using(concept) left join works w using(book_id) group by 1,2""")
    db.execute("""insert into author_concepts select author,concept,branch,sum(w),count(distinct book_id)
        from works join wc_weighted using(book_id) group by 1,2,3""")
    db.execute("""insert into tag_concepts
        with tags as (select distinct book_id,theme_norm tag from s.book_themes where coalesce(theme_norm,'')<>''),
        totals as (select tag,count(*) n from tags group by tag having count(*)>=2),
        weights as (select tag,concept,sum(w) wt,count(*) works from tags join wc_weighted using(book_id) group by 1,2)
        select tag,concept,works,n,round(wt/sum(wt) over(partition by tag),3) from weights join totals using(tag)
        qualify row_number() over(partition by tag order by wt desc,concept)<=3""")
    db.execute("""insert into author_similarity
        with cn as (select author,sqrt(sum(weight*weight)) n from author_concepts group by author),
        sn as (select author,sqrt(sum(refs*refs)) n from author_scripture group by author),
        cc as (select a.author a,b.author b,sum(a.weight*b.weight) dot from author_concepts a
              join author_concepts b using(concept) where a.author<>b.author group by 1,2),
        ss as (select a.author a,b.author b,sum(a.refs*b.refs) dot from author_scripture a
              join author_scripture b using(bible_book) where a.author<>b.author group by 1,2),
        sims as (select cc.a,cc.b,cc.dot/(x.n*y.n) cs,coalesce(ss.dot/(sx.n*sy.n),0) sc
              from cc join cn x on cc.a=x.author join cn y on cc.b=y.author left join ss using(a,b)
              left join sn sx on cc.a=sx.author left join sn sy on cc.b=sy.author)
        select a,b,nb.works,round(cs,3),round(sc,3),round(0.7*cs+0.3*sc,3)
        from sims join authors na on a=na.author join authors nb on b=nb.author
        where na.works>=2 and nb.works>=2
        qualify row_number() over(partition by a order by 0.7*cs+0.3*sc desc,b)<=15""")


def build(trial, out):
    dest = out / "databases"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "puritas-ontology.duckdb"
    check(not path.exists(), "Choose a new edition directory")
    for name in ("puritas.duckdb", "puritas-summaries.duckdb"):
        check(sha(dest / name) == sha(trial / "databases" / name), name + " differs from verified trial")
    with Path(__file__).with_name("review.tsv").open() as f:
        decisions = list(csv.DictReader(f, delimiter="\t"))
    report = json.loads((trial / "report.json").read_text())
    ids = {r["tcp_id"]: r["book_id"] for r in report["changed"]}
    check(len(decisions) == len(ids) == 17 and set(ids) == {r["tcp"] for r in decisions}, "Review coverage")
    with duckdb.connect(str(path), config={"memory_limit": "1400MB", "threads": 3}) as db:
        attach(db, trial / "databases" / path.name, "src")
        attach(db, dest / "puritas.duckdb", "corpus")
        attach(db, dest / "puritas-summaries.duckdb", "s")
        db.execute('copy from database src to "puritas-ontology"')
        db.execute("create temp table changed as select distinct book_id id from corpus.passage_map")
        check(
            set(ids.values()) == {r[0] for r in db.execute("select * from changed").fetchall()},
            "Wrong database",
        )
        db.execute("begin")
        db.execute(
            "create table edition_review(book_id varchar primary key,tcp varchar,passages int[],rationale varchar)"
        )
        for row in decisions:
            code = row["tcp"]
            bid = ids[code]
            passages = list(map(int, row["passages"].split()))
            check(
                db.execute(
                    "select count(*) from corpus.passages where book_id=? and ordinal in (select unnest(?))",
                    [bid, passages],
                ).fetchone()[0]
                == len(passages),
                code,
            )
            db.execute("insert into edition_review values (?,?,?,?)", [bid, code, passages, row["rationale"]])
            db.execute("delete from work_concepts where book_id=? and role='secondary'", [bid])
            db.execute("delete from work_facets where book_id=? and facet='opponent'", [bid])
            for t in ("work_class", "work_concepts", "work_facets"):
                db.execute(f"update {t} set source='review_v3' where book_id=?", [bid])
            db.execute("update work_class set recheck_note=? where book_id=?", [row["rationale"], bid])
            sec = row["secondary"].split()
            check(len(set(sec)) == len(sec) <= 4, code)
            db.execute(
                """insert into work_concepts select book_id,concept,branch,'secondary',round(score/3,3),'review_v3'
                from work_concept_scores where book_id=? and concept in (select unnest(?))""",
                [bid, sec],
            )
            opp = [] if row["opponents"] == "-" else row["opponents"].split()
            for value in opp:
                check(
                    db.execute(
                        "select 1 from facet_values where facet='opponent' and value=?", [value]
                    ).fetchone(),
                    value,
                )
                db.execute("insert into work_facets values (?,'opponent',?,null,'review_v3')", [bid, value])
        refresh(db)
        for row in decisions:
            pc, sec, op = db.execute(
                "select main_concept,secondary,opponents from works where book_id=?", [ids[row["tcp"]]]
            ).fetchone()
            check(set(sec) == set(row["secondary"].split()) and pc not in sec, row["tcp"])
            check(set(op or []) == set(row["opponents"].split()) - {"-"}, row["tcp"])
        for table in ("works", "work_class", "work_concepts", "work_facets"):
            for a, b in (("src.", ""), ("", "src.")):
                check(
                    not db.execute(f"""select * from {a}{table} where book_id not in (select id from changed)
                       except all select * from {b}{table}""").fetchone(),
                    "Unrelated changes " + table,
                )
        check(
            db.execute("select sum(words_primary) from concept_stats").fetchone()[0] == 365765932,
            "Wrong total",
        )
        db.execute("delete from meta where key='ember_v5_trial'")
        db.execute(
            "insert into meta values ('review_v3',?)",
            [
                json.dumps(
                    {
                        "works": 17,
                        "model": "Muse Ember 1.1",
                        "method": "v5 rubric plus editorial review. See edition_review for passage references and rationale.",
                    }
                )
            ],
        )
        db.execute("commit")
        db.execute("checkpoint")
    checksums = {name.name: sha(name) for name in sorted(dest.glob("*.duckdb"))}
    (out / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in checksums.items()))
    print(checksums, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trial", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    build(args.trial, args.out)
