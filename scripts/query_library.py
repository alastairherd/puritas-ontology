# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1"]
# ///
"""Navigate the released Puritan Library databases and return JSON."""

import argparse
from contextlib import closing
import json
from pathlib import Path

import duckdb

from export_catalog import DATABASES, rows


def attach(db, directory, *aliases):
    for alias in aliases:
        name, _ = DATABASES[alias]
        path = directory / name
        if not path.is_file():
            raise SystemExit(f"Missing {path}. See the database downloads in README.md.")
        escaped_path = str(path.resolve()).replace("'", "''")
        db.execute(f"ATTACH '{escaped_path}' AS {alias} (READ_ONLY)")


def topics(db, args):
    attach(db, args.db_dir, "ontology")
    return rows(db, """
        SELECT b.label AS branch, c.concept, c.description, s.works_primary, s.works_any
        FROM ontology.concepts c JOIN ontology.branches b USING (branch)
        LEFT JOIN ontology.concept_stats s USING (concept)
        ORDER BY b.ord, c.ord
    """)


def works(db, args):
    attach(db, args.db_dir, "ontology")
    if args.scripture_book:
        attach(db, args.db_dir, "summaries")
    conditions, params = [], []
    if args.concept:
        conditions.append("""
            EXISTS (SELECT 1 FROM ontology.work_concepts c
                    WHERE c.book_id = w.book_id AND c.concept = ?
                      AND (c.role = 'primary' OR ?))
        """)
        params.extend([args.concept, args.include_secondary])
    if args.author:
        conditions.append("contains(lower(w.author), lower(?))")
        params.append(args.author)
    if args.form:
        conditions.append("w.form = ?")
        params.append(args.form)
    if args.scripture_book:
        conditions.append("""
            EXISTS (SELECT 1 FROM summaries.book_scripture s
                    WHERE s.book_id = w.book_id AND lower(s.bible_book) = lower(?)
                      AND (? IS NULL OR s.chapter = ?))
        """)
        params.extend([args.scripture_book, args.chapter, args.chapter])
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    return rows(db, f"""
        SELECT w.book_id, w.author, w.title, w.words, w.main_concept, w.secondary,
               w.form, w.region, w.one_line
        FROM ontology.works w {where}
        ORDER BY (w.main_concept = ?) DESC NULLS LAST, w.jev_confidence DESC NULLS LAST,
                 w.author, w.title, w.book_id LIMIT ?
    """, [*params, args.concept, args.limit])


def book(db, args):
    attach(db, args.db_dir, "corpus", "summaries")
    matches = rows(db, """
        SELECT b.id AS book_id, b.author, b.title, b.passages, b.eebo_url,
               s.one_line, s.overview, s.thesis, s.argument, s.confidence,
               c.missing_page_gaps
        FROM corpus.books b LEFT JOIN summaries.summaries s ON s.book_id = b.id
        LEFT JOIN corpus.book_completeness c ON c.book_id = b.id
        WHERE b.id = ?
    """, [args.book_id])
    if not matches:
        raise SystemExit(f"No work found with ID {args.book_id!r}.")
    details = matches[0]
    details["project_puritas_edition"] = f"https://drive.google.com/file/d/{args.book_id}/view"
    details["sections"] = rows(db, """
        SELECT ordinal, heading, first_passage, last_passage, summary
        FROM summaries.sections WHERE book_id = ? AND ordinal >= ?
        ORDER BY ordinal LIMIT ?
    """, [args.book_id, args.start, args.limit])
    return details


def passages(db, args):
    attach(db, args.db_dir, "corpus")
    if args.original_ordinals and db.execute("""
        SELECT count(*) FROM duckdb_tables()
        WHERE database_name='corpus' AND schema_name='main' AND table_name='passage_map'
    """).fetchone()[0] and db.execute("""
        SELECT EXISTS (SELECT 1 FROM corpus.passage_map WHERE book_id=?)
    """, [args.book_id]).fetchone()[0]:
        return rows(db, """
            WITH slices AS (
                SELECT m.old_ordinal, m.new_ordinal, m.old_first_segment,
                       string_split(p.text, chr(10)||chr(10))[
                         m.new_first_segment-p.start_segment+1:m.new_last_segment-p.start_segment+1
                       ] AS pieces
                FROM corpus.passage_map m JOIN corpus.passages p
                  ON p.book_id=m.book_id AND p.ordinal=m.new_ordinal
                WHERE m.book_id=? AND m.old_ordinal>=? AND m.old_ordinal<?
            ), restored AS (
                SELECT old_ordinal AS original_ordinal,
                       list(new_ordinal ORDER BY old_first_segment) AS current_ordinals,
                       string_agg(array_to_string(pieces, chr(10)||chr(10)), chr(10)||chr(10)
                                  ORDER BY old_first_segment) AS body
                FROM slices GROUP BY old_ordinal
            )
            SELECT original_ordinal, current_ordinals, left(body,6000) AS text,
                   length(body)>6000 AS truncated
            FROM restored ORDER BY original_ordinal
        """, [args.book_id, args.start, args.start + args.limit])
    return rows(db, """
        SELECT ordinal, heading, left(text, 6000) AS text,
               length(text) > 6000 AS truncated
        FROM corpus.passages WHERE book_id = ? AND ordinal >= ?
        ORDER BY ordinal LIMIT ?
    """, [args.book_id, args.start, args.limit])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-dir", type=Path, default=Path("databases"))
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("topics", help="list ontology concepts and their scope").set_defaults(run=topics)

    find = subcommands.add_parser("works", help="shortlist works by subject, author, form or Scripture")
    find.add_argument("--concept")
    find.add_argument("--include-secondary", action="store_true")
    find.add_argument("--author")
    find.add_argument("--form")
    find.add_argument("--scripture-book", help="canonical database name, for example psalms or 1 john")
    find.add_argument("--chapter", type=int)
    find.add_argument("--limit", type=int, default=10, choices=range(1, 51), metavar="1–50")
    find.set_defaults(run=works)

    for name, run, start_meaning, default_limit, maximum in (
        ("book", book, "SECTION_ORDINAL", 10, 50),
        ("passages", passages, "PASSAGE_ORDINAL", 3, 10),
    ):
        command = subcommands.add_parser(name)
        command.add_argument("book_id")
        if name == "passages":
            command.add_argument("--original-ordinals", action="store_true",
                                 help="Read pre-cleanup passage numbers using the trial citation map")
        command.add_argument("--from", dest="start", type=int, default=1, metavar=start_meaning)
        command.add_argument("--limit", type=int, default=default_limit, choices=range(1, maximum + 1), metavar=f"1–{maximum}")
        command.set_defaults(run=run)

    args = parser.parse_args()
    if args.command == "works" and args.chapter is not None and (not args.scripture_book or args.chapter < 1):
        parser.error("--chapter requires a positive chapter number and --scripture-book.")
    if getattr(args, "start", 1) < 1:
        parser.error("--from requires a positive ordinal.")
    with closing(duckdb.connect(config={"threads": "2"})) as db:
        print(json.dumps(args.run(db, args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
