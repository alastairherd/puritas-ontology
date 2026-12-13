# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1", "lxml==6.2.0"]
# ///
"""Build a separate local index from a verified full run. Never open a source for writing."""

import argparse
import json
import sys
from contextlib import closing
from pathlib import Path

import duckdb
from structure import check, digest


def load_trial(root, out):
    report = json.loads((out / "report.json").read_text())
    check(report["full"], "Need full scan")
    changed = {r["book_id"]: r for r in report["changed"]}
    with closing(duckdb.connect(str(root / "puritas.duckdb"), read_only=True)) as db:
        check(report["scanned"] == db.execute("select count(*) from books").fetchone()[0], "Incomplete scan")
    for r in changed.values():
        check(
            digest((out / "rows" / (r["book_id"] + ".json")).read_bytes()) == r["rows_sha256"],
            "Staged text changed after verification",
        )
        for path, key in [(root, "source"), (out, "staged")]:
            check(
                digest((path / "Project Puritas" / r["filename"]).read_bytes()) == r[key + "_epub_sha256"],
                "EPUB changed after verification",
            )
    return changed


def connect(root, dest, name):
    path = dest / name
    check(not path.exists(), f"Refusing to overwrite {path}")
    db = duckdb.connect(
        str(path),
        config={"extension_directory": str(root / ".duckdb-extensions"), "memory_limit": "2GB", "threads": 3},
    )
    db.execute("LOAD fts")
    src = str(root / name).replace("'", "''")
    db.execute(f"ATTACH '{src}' AS src (READ_ONLY)")
    return db


def insert(db, table, rows):
    if rows:
        args = ",".join("?" for _ in rows[0])
        db.executemany(f"insert into {table} values ({args})", rows)


def build_corpus(root, out, dest, changed):
    with closing(connect(root, dest, "puritas.duckdb")) as c:
        c.execute("create temp table affected (id varchar primary key)")
        insert(c, "affected", [(bid,) for bid in changed])
        for table, ddl in c.execute("""select table_name,sql from duckdb_tables()
            where database_name='src' and schema_name='main'""").fetchall():
            c.execute(ddl)
            key = "id" if table == "books" else "book_id"
            c.execute(
                f"insert into {table} select * from src.{table} where {key} not in (select id from affected)"
            )
        c.execute("""create table passage_map(book_id varchar, old_ordinal int, new_ordinal int,
                  old_first_segment int, old_last_segment int, new_first_segment int, new_last_segment int)""")
        for bid, r in changed.items():
            book, parts, comp, gaps = json.loads((out / "rows" / (bid + ".json")).read_bytes())
            check(book[0] == bid and len(parts) == r["passages"], "Mismatched staged rows")
            c.execute("begin")
            insert(c, "books", [book])
            insert(c, "passages", parts)
            insert(c, "book_completeness", [comp + [c.execute("select now()").fetchone()[0]]])
            insert(c, "book_gaps", gaps)
            c.execute(
                """insert into passage_map select ?,* from read_csv(?,header=true)""",
                [bid, str(out / "audit" / (bid + ".csv"))],
            )
            c.execute("commit")
            print("Indexed", book[3], flush=True)
        # Compare each mapped slice directly between the two databases, independently
        # of the XML extraction step. The ordinals can change at section boundaries.
        missing = c.execute("""
            with slices as (
                select m.*, p.start_segment a,p.end_segment b,
                string_split(p.text,chr(10)||chr(10)) old_text,
                q.start_segment x,q.end_segment y,
                string_split(q.text,chr(10)||chr(10)) new_text,
                lag(old_last_segment,1,0) over(partition by m.book_id order by old_first_segment) prev
                from passage_map m
                left join src.passages p on p.book_id=m.book_id and p.ordinal=m.old_ordinal
                left join passages q on q.book_id=m.book_id and q.ordinal=m.new_ordinal)
            select count(*) from slices where a is null or x is null or old_first_segment<>prev+1
              or old_first_segment<a or old_last_segment>b or new_first_segment<x or new_last_segment>y
              or old_text[old_first_segment-a+1:old_last_segment-a+1] is distinct from
                 new_text[new_first_segment-x+1:new_last_segment-x+1]""").fetchone()[0]
        check(not missing, f"{missing} invalid mappings")
        check(
            c.execute(
                "select count(*) from (select distinct book_id,old_ordinal from passage_map)"
            ).fetchone()[0]
            == sum(r["original_passages"] for r in changed.values()),
            "Missing source passages",
        )
        check(
            c.execute("select sum(old_last_segment-old_first_segment+1) from passage_map").fetchone()[0]
            == sum(r["verified_segments"] for r in changed.values()),
            "Missing segments",
        )
        check(
            not c.execute("""select b.id from books b left join passages p on p.book_id=b.id
              group by b.id,b.passages having count(p.ordinal)<>b.passages or min(p.ordinal)<>1
              or max(p.ordinal)<>b.passages or count(distinct p.ordinal)<>b.passages""").fetchall(),
            "Passage coverage failure",
        )
        for t in ["books", "book_completeness", "gap_supplements"]:
            check(
                c.execute(f"select count(*) from {t}").fetchone()
                == c.execute(f"select count(*) from src.{t}").fetchone(),
                t + " coverage failure",
            )
        c.execute("detach src")
        c.execute("checkpoint")
    index_fts(root, dest)


def index_fts(root, dest):
    path = dest / "puritas.duckdb"
    check(path.is_file() and not path.samefile(root / path.name), "Refusing to write source index")
    with closing(
        duckdb.connect(
            str(path),
            config={
                "extension_directory": str(root / ".duckdb-extensions"),
                "memory_limit": "2GB",
                "threads": 3,
            },
        )
    ) as db:
        db.execute("load fts")
        for table, fields in [
            ("passages", "'id','text','heading'"),
            ("gap_supplements", "'supp_id','text','source_title'"),
        ]:
            print("Building full text search", table, flush=True)
            db.execute(f"""pragma create_fts_index('{table}',{fields},
                          stemmer='porter',stopwords='english',overwrite=1)""")
            count = db.execute(f"select count(*) from fts_main_{table}.docs").fetchone()
            check(count == db.execute(f"select count(*) from {table}").fetchone(), "Search coverage failure")
        check(
            db.execute("""select count(*) from passages where book_id='1QcVqHLEligv8b-i93jT2ecxJSZz1kPBv'
              and fts_main_passages.match_bm25(id,'prolixity') is not null""").fetchone()[0],
            "Search smoke test failed",
        )
        db.execute("checkpoint")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("target", choices=["corpus", "metadata"])
    args = p.parse_args()
    root, out = args.root.resolve(), args.out.resolve()
    dest = out / "databases"
    dest.mkdir(exist_ok=True)
    changed = load_trial(root, out)
    if args.target == "corpus":
        build_corpus(root, out, dest, changed)
    else:
        sys.path.insert(0, str(root))
        from metadata import build_metadata

        build_metadata(root, out, dest, changed)


if __name__ == "__main__":
    main()
