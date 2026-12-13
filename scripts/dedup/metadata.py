"""Local trial projection. Keep model output only for sections whose complete text survives."""

import csv
import itertools
import json
import re
from collections import defaultdict
from contextlib import closing

from index_trial import connect, insert
from structure import check


def project(out, bid, original):
    _, passages, _, _ = json.loads((out / "rows" / (bid + ".json")).read_bytes())
    by_old = defaultdict(list)
    with (out / "audit" / (bid + ".csv")).open() as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            old, new, _, _, start, end = map(int, row)
            by_old[old].append((new, start, end))

    # A section is reusable only when both ends and every intervening segment
    # agree. Choose non-overlapping matches that cover the most new passages.
    size = len(passages)
    options = defaultdict(list)
    for section in original:
        spans = [s for n in range(section[4], section[5] + 1) for s in by_old[n]]
        first, last = spans[0][0], spans[-1][0]
        if spans[0][1] != passages[first - 1][5] or spans[-1][2] != passages[last - 1][6]:
            continue
        if any(a[2] + 1 != b[1] for a, b in itertools.pairwise(spans)):
            continue
        options[first].append((last, section))
    scores = [0] * (size + 2)
    choices = {}
    for first in range(size, 0, -1):
        scores[first] = scores[first + 1]
        for last, section in options[first]:
            score = scores[last + 1] + last - first + 1
            if score > scores[first]:
                scores[first] = score
                choices[first] = last, section

    new_rows, reused = [], []
    first = 1
    while first <= size:
        ordinal = len(new_rows) + 1
        if first in choices:
            last, previous = choices[first]
            row = list(previous)
            reused.append((bid, row[1], ordinal))
            row[1], row[4], row[5] = ordinal, first, last
            if row[-1] is not None:
                mapped = by_old[row[-1]]
                if len(mapped) == 1:
                    row[-1] = mapped[0][0]
                else:
                    row[14], row[17], row[18], row[19] = False, "none", None, None
            row[2] = re.sub(r" \(part \d+/\d+\)$", "", row[2] or "")
        else:
            last = first
            while last < size and last + 1 not in choices and last - first < 19:
                last += 1
            # This source extract is explicitly labelled. Never attach a summary
            # for materially different text or manufacture a replacement label.
            chunk = passages[first - 1 : last]
            heading = chunk[0][4]
            excerpt = " ".join(" ".join(r[7] for r in chunk).split())
            if len(excerpt) > 350:
                excerpt = excerpt[:350].rsplit(" ", 1)[0] + "…"
            refs = list(dict.fromkeys(s for r in chunk for s in r[8].split("; ") if s))
            row = [
                bid,
                ordinal,
                heading,
                0,
                first,
                last,
                1,
                "excerpt",
                "Opening excerpt — " + excerpt,
                "[]",
                json.dumps(refs),
                json.dumps([True] * len(refs)),
                "[]",
                None,
                False,
                None,
                None,
                "none",
                None,
                None,
            ]
        row[3] = sum(len(r[7].split()) for r in passages[first - 1 : last])
        new_rows.append(row)
        first = last + 1
    return new_rows, reused


def clone(db, skip=()):
    for name, ddl in db.execute("""select table_name,sql from duckdb_tables()
            where database_name='src' and schema_name='main'""").fetchall():
        if name in skip:
            continue
        db.execute(ddl)
        db.execute(f'insert into "{name}" select * from src."{name}"')
    for (sql,) in db.execute("""select sql from duckdb_indexes() where database_name='src'
                             and schema_name='main'""").fetchall():
        if sql:
            db.execute(sql)


def build_metadata(root, out, dest, changed):
    note = (
        "Trial edition. The overview and classification come from the original EPUB. "
        "Section summaries cover matching text only. Opening excerpts mark boundaries "
        "that need fresh summaries. Earlier warnings refer to the original file."
    )
    report = {}
    with closing(connect(root, dest, "puritas-summaries.duckdb")) as db:
        clone(db, {"book_search", "book_themes", "book_scripture", "section_search", "section_scripture"})
        db.execute("create table retained_sections(book_id varchar,old_ordinal int,new_ordinal int)")
        db.execute("begin")
        for bid, r in changed.items():
            original = db.execute(
                "select * from src.sections where book_id=? order by ordinal", [bid]
            ).fetchall()
            rows, reused = project(out, bid, original)
            report[bid] = {
                "previous": len(original),
                "sections": len(rows),
                "matched": len(reused),
                "excerpts": len(rows) - len(reused),
                "excerpt_words": sum(s[3] for s in rows if s[7] == "excerpt"),
            }
            db.execute("delete from sections where book_id=?", [bid])
            insert(db, "sections", rows)
            insert(db, "retained_sections", reused)
            db.execute(
                """update books set words=?, passages=?, sections=?, anchors=null, checks=null
                          where book_id=?""",
                [r["words"], r["passages"], len(rows), bid],
            )
            warnings = db.execute("select warnings from summaries where book_id=?", [bid]).fetchone()[0]
            # Old section numbers are invalid after the projection.
            db.execute(
                """update summaries set structure='[]',argument='',warnings=? where book_id=?""",
                [json.dumps([note] + json.loads(warnings or "[]")), bid],
            )
        db.execute("commit")
        check(
            not db.execute("""select s.book_id from sections s join books b using(book_id)
                         where s.last_passage>b.passages or s.first_passage>s.last_passage
                         or s.anchor_passage not between s.first_passage and s.last_passage""").fetchone(),
            "Invalid section or anchor",
        )
        db.execute("checkpoint")
    index_summaries(root, dest)
    with closing(connect(root, dest, "puritas-ontology.duckdb")) as db:
        clone(db)
        for bid, r in changed.items():
            db.execute("update works set words=? where book_id=?", [r["words"], bid])
        db.execute(
            "update authors set words=(select sum(w.words) from works w where w.author=authors.author)"
        )
        db.execute("""update concept_stats set words_primary=coalesce((
            select sum(w.words) from works w where w.main_concept=concept_stats.concept),0)""")
        db.execute("insert into meta values ('trial', ?)", [json.dumps(note)])
        totals = [
            db.execute(f"select sum({col}) from {t}").fetchone()[0]
            for t, col in [("works", "words"), ("authors", "words"), ("concept_stats", "words_primary")]
        ]
        check(len(set(totals)) == 1, "Inconsistent ontology counts")
        print("Classified words", totals[0], flush=True)
        db.execute("checkpoint")
    (out / "summaries.json").write_text(json.dumps(report, indent=2) + "\n")


def index_summaries(root, dest):
    # Existing builder regenerates lookup tables and both BM25 indexes. Load the
    # locally installed extension directly, with no network install or live writes.
    import duckdb

    import build_v4_index
    import puritas_index as pi

    def local(path, read_only=False):
        check(path == dest / "puritas-summaries.duckdb" and not read_only, "Wrong summary destination")
        db = duckdb.connect(
            str(path),
            config={
                "extension_directory": str(root / ".duckdb-extensions"),
                "memory_limit": "1400MB",
                "threads": 2,
            },
        )
        db.execute("load fts")
        return db

    old_db, old_connect = build_v4_index.DB, pi.connect
    try:
        build_v4_index.DB = str(dest / "puritas-summaries.duckdb")
        pi.connect = local
        build_v4_index.main()
    finally:
        build_v4_index.DB, pi.connect = old_db, old_connect
