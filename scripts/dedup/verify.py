# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1", "lxml==6.2.0"]
# ///
"""Check a completed private trial and write the edition and boundary reports."""

import argparse
import csv
import json
import zipfile
from contextlib import closing
from pathlib import Path

import duckdb
from index_trial import load_trial
from structure import MEMBER, check, digest, pages, parse, restore


def verify_epub(root, out, r, joins):
    name = r["filename"]
    audit = json.loads((out / "audit" / (r["book_id"] + ".json")).read_bytes())
    with (
        zipfile.ZipFile(out / "Project Puritas" / name) as new,
        zipfile.ZipFile(root / "Project Puritas" / name) as old,
    ):
        raw = old.read(MEMBER)
        clean = new.read(MEMBER)
        check(restore(clean, audit) == raw, "Source restoration failed")
        check(
            old.namelist() == new.namelist()
            and all(old.read(k) == new.read(k) for k in old.namelist() if k != MEMBER),
            "Archive changes outside the text",
        )
    # Independently check that retained wrappers have identical raw bytes and
    # still occur in their original sequence, including legitimate repetitions.
    kept = set(audit["kept"])
    before = [(i, digest(raw[a:b])) for i, a, b in pages(raw) if i in kept]
    after = [digest(clean[a:b]) for i, a, b in pages(clean)]
    check([h for _, h in before] == after, "Retained page sequence changed")
    check(len(after) == r["retained"] and len(audit["copies"]) == r["copies"], "Unexpected page count")
    docs = parse(clean).findall('.//*[@id="docpage"]')
    context = {}
    for i, el in zip(audit["kept"], docs, strict=True):
        words = " ".join(" ".join(el.itertext()).split())
        context[i] = (words[:240], words[-240:])
    for a, b in r["joins"]:
        joins.writerow([r["tcp_id"], name, a, b, context[a][1], context[b][0]])


def verify_db(root, out, changed):
    with closing(
        duckdb.connect(
            config={
                "threads": 2,
                "memory_limit": "1100MB",
                "extension_directory": str(root / ".duckdb-extensions"),
            }
        )
    ) as db:
        db.execute("load fts")
        for alias, name in [
            ("orig", "puritas"),
            ("trial", "puritas"),
            ("s", "puritas-summaries"),
            ("o", "puritas-ontology"),
        ]:
            path = (root if alias == "orig" else out / "databases") / (name + ".duckdb")
            db.execute("attach '" + str(path).replace("'", "''") + "' as " + alias + " (read_only)")
        db.execute("create temp table affected as select distinct book_id from trial.passage_map")
        ids = {r[0] for r in db.execute("select * from affected").fetchall()}
        check(ids == set(changed), "Wrong set of affected IDs")

        def unchanged(alias):
            return db.execute(f"""select book_id,count(*),sum(hash(p)),bit_xor(hash(p))
                from {alias}.passages p where book_id not in (select * from affected)
                group by book_id order by book_id""").fetchall()

        same = unchanged("trial")
        check(same == unchanged("orig"), "Unrelated passage changes")
        check(
            not db.execute("""select * from orig.gap_supplements except all
                                select * from trial.gap_supplements""").fetchone(),
            "Supplement changed",
        )
        check(
            not db.execute("""with t as (
                  select book_id,count(*) n,sum(length(text)-length(replace(text,' ',''))+1) w
                  from trial.passages where book_id in (select * from affected) group by book_id)
                  select t.* from t left join s.books b using(book_id) left join o.works a using(book_id)
                  where b.passages is distinct from n or b.words is distinct from w
                     or a.words is distinct from w""").fetchone(),
            "Catalogue and passage totals disagree",
        )
        check(
            not db.execute("""with ordered as (
              select *,lag(last_passage,1,0) over(partition by book_id order by ordinal) prev
              from s.sections where book_id in (select * from affected))
              select b.book_id from ordered t join s.books b using(book_id)
              group by b.book_id,b.passages,b.sections
              having max(t.last_passage)<>b.passages or count(*)<>b.sections
                 or bool_or(t.first_passage<>prev+1)""").fetchone(),
            "Section coverage failure",
        )
        counts = {}
        for table, key in [
            ("trial.passages", "passages"),
            ("trial.books", "epubs"),
            ("o.works", "classified"),
            ("s.sections", "sections"),
            ("trial.gap_supplements", "supplements"),
        ]:
            counts[key] = db.execute("select count(*) from " + table).fetchone()[0]
        for alias, table, key in [
            ("trial", "passages", "id"),
            ("s", "book_search", "book_id"),
            ("s", "section_search", "section_id"),
        ]:
            check(
                not db.execute(f"""select {key} from {alias}.{table}
                except select name from {alias}.fts_main_{table}.docs""").fetchone(),
                "Missing search documents",
            )
        counts["catalogue_words"] = db.execute("select sum(words) from o.works").fetchone()[0]
        counts["unchanged_books"] = len(same)
        return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--editions-only", action="store_true")
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    changed = load_trial(root, out)
    summaries = json.loads((out / "summaries.json").read_bytes())
    fresh = all("regenerated" in item for item in summaries.values())
    with (out / "joins.csv").open("w") as f, (out / "editions.csv").open("w") as g:
        joins = csv.writer(f)
        joins.writerow(["TCP", "File", "Left page", "Right page", "Left ending", "Right beginning"])
        books = csv.writer(g)
        keys = [
            "book_id",
            "filename",
            "tcp_id",
            "old_words",
            "words",
            "original_passages",
            "passages",
            "verified_segments",
            "copies",
            "retained",
            "tcp_roots",
            "tcp_matches",
            "ordered_matches",
            "gateway_errors",
            "unmatched_windows",
        ]
        coverage = (
            ["regenerated", "recovered_words"] if fresh else ["preserved_summaries", "boundary_excerpts"]
        )
        books.writerow(keys + coverage + ["TCP source", "Project Puritas"])
        for bid, r in changed.items():
            verify_epub(root, out, r, joins)
            books.writerow(
                [r[k] for k in keys]
                + [
                    summaries[bid]["regenerated" if fresh else "matched"],
                    r.get("recovered_words", 0) if fresh else summaries[bid]["excerpts"],
                    "https://github.com/textcreationpartnership/" + r["tcp_id"],
                    "https://drive.google.com/file/d/" + bid + "/view",
                ]
            )
    if args.editions_only:
        return
    totals = verify_db(root, out, changed)
    for key in [
        "verified_segments",
        "copies",
        "retained",
        "tcp_matches",
        "ordered_matches",
        "gateway_errors",
        "old_words",
        "words",
        "original_passages",
    ]:
        totals[key] = sum(r[key] for r in changed.values())
    totals["new_passages_affected"] = sum(r["passages"] for r in changed.values())
    totals["joins"] = sum(len(r["joins"]) for r in changed.values())
    totals["affected"] = len(changed)
    if fresh:
        totals["recovered_words"] = sum(r.get("recovered_words", 0) for r in changed.values())
    for key in ("regenerated",) if fresh else ("matched", "excerpts", "excerpt_words"):
        totals[key] = sum(s[key] for s in summaries.values())
    if fresh:
        totals["isolated_rereads"] = sum(len(s["isolated_sections"]) for s in summaries.values())
        totals["excerpt_anchors"] = sum(len(s["excerpt_anchors"]) for s in summaries.values())
        with closing(duckdb.connect(str(out / "databases/puritas-summaries.duckdb"), read_only=True)) as db:
            for alias, name in [("corpus", "puritas"), ("ontology", "puritas-ontology")]:
                path = str(out / "databases" / (name + ".duckdb")).replace("'", "''")
                db.execute(f"attach '{path}' as {alias} (read_only)")
            check(
                not db.execute("""select s.book_id from sections s
                left join corpus.passages p on p.book_id=s.book_id and p.ordinal=s.anchor_passage
                where s.book_id in (select book_id from corpus.passage_map)
                  and (p.ordinal is null or not coalesce(contains(p.text,s.anchor),false) or s.anchor=''
                  or s.anchor_passage not between s.first_passage and s.last_passage
                  or s.summary is null or trim(s.summary)='' or s.section_type='excerpt')""").fetchone(),
                "Unverified quotation or missing summary",
            )
            totals["reassessed"] = db.execute("""select count(*) from ontology.works w join classification c
                using(book_id) where c.valid and w.source='ember_v5_trial' and w.book_id in
                (select book_id from corpus.passage_map)""").fetchone()[0]
            check(totals["reassessed"] == len(changed), "Missing classification")
    (out / "verified.json").write_text(json.dumps(totals, indent=2) + "\n")
    print(totals)


if __name__ == "__main__":
    main()
