"""Rebuild a private catalogue from v4 summaries and independent Ember v5 assessments."""

import argparse
import csv
import json
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

import duckdb
from index_trial import connect, insert, load_trial
from metadata import clone, index_summaries
from reassess import validate
from refresh import save
from structure import check, digest


def load(out, row):
    import run_v4 as r

    code = row["tcp_id"]
    raw = (out / "refined" / (code + ".json")).read_bytes()
    result = json.loads(raw)
    check(
        result["meta"][0] == row["book_id"]
        and result["rows_sha256"] == row["rows_sha256"]
        and result["model"] == r.MODEL_TAG,
        f"{code}: stale summary",
    )
    b = result["book"]
    checks = r.v4.checks(b, result["sections"], len(result["sections"]))
    check(
        checks["structure_ok"] and not checks["empty_sections"] and not checks["missing_book_fields"],
        f"{code}: {checks}",
    )
    cl = r.classification_row(row["book_id"], b.get("classification"))
    check(cl[-2], f"{code}: {cl[-1]}")
    for path in (out / "ember").glob(f"extra-{code}-*.json"):
        usage = json.loads(path.read_bytes())
        for key in ("in", "out", "reasoning", "calls"):
            result["usage"][key] += usage[key]
    return result


def rescore(out, row, result):
    import rescore_anchors as ra

    bid = row["book_id"]
    _, parts, _, _ = json.loads((out / "rows" / (bid + ".json")).read_bytes())
    last = 0
    scored = []
    for n, s in enumerate(result["sections"], 1):
        check(
            n == s["n"] and s["first_passage"] == last + 1 and last < s["last_passage"] <= len(parts),
            f"{bid}: invalid section {n}",
        )
        text = [(p[2], ra.norm(p[7])) for p in parts[last : s["last_passage"]]]
        match, score, ordinal = ra.score_section(s["anchor"], s["anchor_ok"], text)
        # The historic scorer tolerates a word of drift at either end. Pin the
        # actual quoted substring so a repeated phrase cannot select a different page.
        literal = next(
            (p[2] for p in parts[last : s["last_passage"]] if s["anchor"] and s["anchor"] in p[7]), None
        )
        check(literal is not None, f"{bid}: unverified quotation in section {n}")
        ordinal = literal
        if s.get("expounds"):
            body = " ".join(p[7] for p in parts[last : s["last_passage"]])
            s["expounds_found"] = ra.expounds_found(s["expounds"], s["heading"], body)
        scored.append([bid, n, match, score, ordinal])
        last = s["last_passage"]
    check(last == len(parts), f"{bid}: incomplete section coverage")
    return scored


def populate(db, out, changed):
    import run_v4 as r

    catalog = db.execute("select current_database()").fetchone()[0].replace('"', '""')
    db.execute("attach ':memory:' as fresh")
    db.execute("use fresh")
    db.execute(r.SCHEMA)
    db.execute("create table anchors(book_id varchar, ordinal int, kind varchar, score double, passage int)")
    db.execute("create table compat(book_id varchar, argument varchar, scripture json)")
    report = {}
    for bid, row in changed.items():
        result = load(out, row)
        scored = rescore(out, row, result)
        prev = db.execute("select sections from src.books where book_id=?", [bid]).fetchone()[0]
        db.execute(
            """insert into books select * replace (? as words, ? as passages, 1 as attempts)
                   from src.books where book_id=?""",
            [row["words"], row["passages"], bid],
        )
        r.persist(db, bid, result, result["seconds"])
        insert(db, "anchors", scored)
        book = result["book"]
        arg = " ".join(f"[{o['sections']}] {o['content']}" for o in book["structure"])
        refs = list(
            dict.fromkeys(
                str(x) for k in ("scripture_expounded", "scripture_cited") for x in book.get(k) or []
            )
        )
        insert(db, "compat", [[bid, arg, json.dumps(refs, ensure_ascii=False)]])
        report[bid] = {
            "previous": prev,
            "regenerated": len(scored),
            "anchors": Counter(s[2] for s in scored),
            "checks": result["checks"],
            "isolated_sections": result["isolated_sections"],
            "excerpt_anchors": result["excerpt_anchors"],
            "usage": result["usage"],
        }
        print(row["tcp_id"], len(scored), report[bid]["anchors"], flush=True)

    db.execute(f'use "{catalog}"')
    db.execute("begin")
    for table in ("books", "summaries", "sections", "classification"):
        db.execute(f"delete from {table} where book_id in (select book_id from fresh.books)")
        db.execute(f"insert into {table} by name select * from fresh.{table}")
    db.execute("""update summaries s set argument=c.argument,scripture=c.scripture
                from fresh.compat c where s.book_id=c.book_id""")
    db.execute("""update sections s set anchor_match=a.kind,anchor_score=a.score,anchor_passage=a.passage
                from fresh.anchors a where s.book_id=a.book_id and s.ordinal=a.ordinal""")
    db.execute("commit")
    for table in ("books", "summaries", "sections", "classification"):
        check(
            not db.execute(f"""select * from src.{table} where book_id not in (select book_id from fresh.books)
              except all select * from {table}""").fetchone(),
            "Unrelated changes to " + table,
        )
    db.execute("detach fresh")
    return report


def summaries(root, out, changed):
    dest = out / "databases"
    with closing(connect(root, dest, "puritas-summaries.duckdb")) as db:
        clone(db, {"book_search", "book_themes", "book_scripture", "section_search", "section_scripture"})
        report = populate(db, out, changed)
        db.execute("checkpoint")
    save(out / "summaries.json", report)
    index_summaries(root, dest)


def assessment(out, row):
    import snap_v5

    name = row["tcp_id"] + ".json"
    obj = json.loads((out / "classifications" / name).read_bytes())
    check(
        obj["book_id"] == row["book_id"]
        and obj["summary_sha256"] == digest((out / "refined" / name).read_bytes()),
        "Stale ontology input",
    )
    validate(obj, snap_v5.build_questions())
    return obj


def ontology(root, out, changed):
    import build_ontology_v5 as v5

    decisions = {bid: assessment(out, row) for bid, row in changed.items()}
    reviews = {}
    for bid, row in changed.items():
        if row["tcp_id"] == "A26892":
            _, parts, _, _ = json.loads((out / "rows" / (bid + ".json")).read_bytes())
            check(
                "answer of an (implied) Question or Case of Conscience" in parts[3][7],
                "Recheck the Baxter edition before applying this decision",
            )
            answers = decisions[bid]["answers"]
            reviews[bid] = {
                "book_id": bid,
                "main_concept": "conscience_casuistry",
                "form": answers["form"]["choice"],
                "region": answers["region"]["choice"],
                "why": "Source review of Baxter, A Christian Directory, passages 1, 2 and 4. "
                "Baxter distinguishes his practical method from his separate doctrinal work. "
                "He explains that nearly every direction answers an implied question of conscience. "
                "This purpose unites the four parts. General divinity remains a substantial secondary subject.",
            }
    v5_dir = out / "v5"
    v5_dir.mkdir(exist_ok=True)
    for filename in ("works.jsonl", "adjudicate.jsonl"):
        with (root / "ontology/v5" / filename).open() as src, (v5_dir / filename).open("w") as dst:
            for line in src:
                bid = json.loads(line)["book_id"]
                if bid not in changed:
                    dst.write(line)
                elif filename == "works.jsonl":
                    dst.write(json.dumps(decisions[bid], ensure_ascii=False) + "\n")
    with (v5_dir / "adjudicate.jsonl").open("a") as dst:
        for decision in reviews.values():
            dst.write(json.dumps(decision, ensure_ascii=False) + "\n")
    dest = out / "databases"
    path = dest / "puritas-ontology.duckdb"
    check(not path.exists(), "Refusing to overwrite ontology")
    v5.V5_DIR = str(v5_dir)
    v5.SUMDB = str(dest / "puritas-summaries.duckdb")
    v5.RAWDB = str(dest / "puritas.duckdb")
    v5.OUT = str(path)
    v5.main()
    with duckdb.connect(str(path), config={"memory_limit": "1GB", "threads": 2}) as db:
        original = str(root / path.name).replace("'", "''")
        db.execute(f"attach '{original}' as src (read_only)")
        db.execute("create temp table assessed(book_id varchar, why varchar)")
        insert(db, "assessed", [(bid, reviews.get(bid, x)["why"]) for bid, x in decisions.items()])
        for t in ("work_class", "work_concepts", "work_facets", "works"):
            db.execute(
                f"update {t} set source='ember_v5_trial' where book_id in (select book_id from assessed)"
            )
        for bid in reviews:
            # An independent score for an alternative is not a probability of the adjudicated choice.
            for table in ("works", "work_class"):
                db.execute(f"update {table} set jev_confidence=null where book_id=?", [bid])
            db.execute("update work_concepts set prob=null where book_id=? and role='primary'", [bid])
        db.execute("update work_class w set recheck_note=a.why from assessed a where w.book_id=a.book_id")
        db.execute(
            "insert into meta values ('ember_v5_trial',?)",
            [
                json.dumps(
                    {
                        "books": len(changed),
                        "model": "meta/muse-ember-1.1#high",
                        "scores": "v5 rubric, Ember self-rated confidence for trial works",
                    }
                )
            ],
        )
        for t in (
            "work_class",
            "work_concepts",
            "work_facets",
            "works",
            "work_profiles",
            "work_concept_scores",
        ):
            check(
                not db.execute(f"""select * from src.{t} where book_id not in (select book_id from assessed)
                                   except all select * from {t}""").fetchone(),
                "Unexpected change in " + t,
            )
        totals = [
            db.execute(f"select sum({col}) from {t}").fetchone()[0]
            for t, col in (("works", "words"), ("authors", "words"), ("concept_stats", "words_primary"))
        ]
        check(len(set(totals)) == 1, "Inconsistent ontology totals")
        with (out / "classifications.csv").open("w") as f:
            writer = csv.writer(f)
            fields = ["main_concept", "form", "region", "origin", "secondary", "opponents"]
            writer.writerow(
                ["TCP", "Author", "Title", "Reading", "Rubric"]
                + [p + k for k in fields for p in ("Old ", "New ")]
                + ["Rubric rationale", "Source review"]
            )
            for bid, row in changed.items():
                result = load(out, row)
                a = decisions[bid]
                values = db.execute(
                    "select "
                    + ",".join(f"o.{k},n.{k}" for k in fields)
                    + " from src.works o join works n using(book_id) where book_id=?",
                    [bid],
                ).fetchone()
                rubric = a["answers"]["main_concept"]["choice"]
                check(
                    values and values[1] == reviews.get(bid, {}).get("main_concept", rubric),
                    "Missing assessment",
                )
                writer.writerow(
                    [
                        row["tcp_id"],
                        *result["meta"][2:4],
                        result["book"]["classification"]["primary_concept"],
                        rubric,
                        *values,
                        a["why"],
                        reviews.get(bid, {}).get("why", ""),
                    ]
                )
        db.execute("checkpoint")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("target", choices=["summaries", "ontology"])
    args = p.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    sys.path[:0] = [str(root), str(root / ".pipeline_snapshot"), str(root / "ontology")]
    changed = load_trial(root, out)
    if args.target == "summaries":
        summaries(root, out, changed)
    else:
        ontology(root, out, changed)
