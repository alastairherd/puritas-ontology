# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1"]
# ///
"""Export catalogue, summaries, and ontology metadata for the static website."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import duckdb

ROOT = Path(__file__).resolve().parents[1]
BIOGRAPHIES = ROOT / "data" / "author-biographies.json"
RELEASE = "https://github.com/alastairherd/puritas-ontology/releases/download/v3.0.0/"
DATABASES = {
    "corpus": ("puritas.duckdb", "9577650a10f8dfc5a5244723dee07cd9d3952e2e07ae6b7f6e86d224f3a5b0d2"),
    "summaries": ("puritas-summaries.duckdb", "2ff862e76e9329b17cc612d95bcc9b34ffba42474705a26344b4a330c9fa0e7d"),
    "ontology": ("puritas-ontology.duckdb", "2a0985803326b27cda5116e4fe1770583a3eecce80aa76b586a84064a13775f7"),
}


def download(directory):
    for name, digest in DATABASES.values():
        print(f"Downloading {name}", flush=True)
        path = directory / name
        request = Request(RELEASE + name, headers={"User-Agent": "Puritas-Catalogue-Build"})
        with urlopen(request, timeout=120) as source, path.open("wb") as output:
            shutil.copyfileobj(source, output, length=1024 * 1024)
        with path.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {name}")


def rows(db, sql, params=()):
    result = db.execute(sql, params)
    names = [column[0] for column in result.description]
    return [dict(zip(names, row)) for row in result.fetchall()]


def grouped(db, sql, *, column=None):
    groups = defaultdict(list)
    for row in rows(db, sql):
        key = row.pop("id")
        groups[key].append(row[column] if column else row)
    return groups


def web_url(value):
    if not value:
        return None
    try:
        url = urlsplit(value)
        return value if url.scheme in ("http", "https") and url.hostname else None
    except ValueError:
        return None


IMPRINT_RE = re.compile(
    r"(?:printed|imprinted|published|london|edinburgh|oxford|cambridge|boston|glasgow|dublin|amsterdam|leyden|rotterdam|anno|dom\.?)[^\n]{0,80}?\b(1[567]\d{2})\b",
    re.I,
)
OCC_YEAR_RE = re.compile(
    r"(?:printed|published|preached|delivered|dated|written|composed|london|edinburgh|oxford|cambridge|boston)[^.]{0,60}?\b(1[567]\d{2})\b",
    re.I,
)
YEAR_RE = re.compile(r"\b(1[567]\d{2})\b")


def extract_year(title_page, occasion, description, overview):
    text = title_page or ""
    matches = IMPRINT_RE.findall(text)
    if matches:
        return int(matches[-1])
    matches = OCC_YEAR_RE.findall(occasion or "")
    if matches:
        return int(matches[0])
    if len(text) < 1500:
        years = [int(y) for y in YEAR_RE.findall(text) if 1500 <= int(y) <= 1799]
        if years:
            return years[-1]
    for field in (occasion, description, overview):
        years = [int(y) for y in YEAR_RE.findall(field or "") if 1500 <= int(y) <= 1799]
        if years:
            return years[0]
    years = [int(y) for y in YEAR_RE.findall(text) if 1500 <= int(y) <= 1799]
    return years[0] if years else None


def export(directory):
    with closing(duckdb.connect(config={"threads": "2"})) as db:
        for schema, (name, _) in DATABASES.items():
            path = (directory / name).resolve(strict=True)
            escaped_path = str(path).replace("'", "''")
            db.execute(f"ATTACH '{escaped_path}' AS {schema} (READ_ONLY)")

        ontology_tables = {
            r[0] for r in db.execute(
                "SELECT table_name FROM duckdb_tables() WHERE database_name='ontology' AND schema_name='main'"
            ).fetchall()
        }
        has_profiles = "work_profiles" in ontology_tables
        has_similarity = "work_similarity" in ontology_tables
        profile_cols = (
            ", wp.devotional, wp.polemical, wp.exegetical, wp.register, wp.year AS profile_year"
            if has_profiles else ""
        )
        profile_join = "LEFT JOIN ontology.work_profiles wp ON wp.book_id = b.id" if has_profiles else ""

        works = rows(db, f"""
            SELECT b.id, b.title, b.author, b.genre, b.eebo_url AS eebo, b.passages,
                   coalesce(s.words, o.words) AS words, o.main_concept AS topic,
                   o.main_branch AS branch, o.form, o.region, o.secondary, o.opponents AS opponent_facets,
                   coalesce(m.one_line, o.one_line) AS description, m.overview, m.thesis,
                   m.argument, m.structure, m.key_claims, m.opponents, m.occasion, m.audience,
                   m.confidence, m.warnings, c.missing_page_gaps AS gaps{profile_cols}
            FROM corpus.books b
            LEFT JOIN ontology.works o ON o.book_id = b.id
            {profile_join}
            LEFT JOIN summaries.books s ON s.book_id = b.id
            LEFT JOIN summaries.summaries m ON m.book_id = b.id
            LEFT JOIN corpus.book_completeness c ON c.book_id = b.id
            ORDER BY lower(b.author), lower(b.title), b.id
        """)
        sections = grouped(db, """
            SELECT book_id AS id, ordinal, heading, words, summary, key_points
            FROM summaries.sections ORDER BY book_id, ordinal
        """)
        references = grouped(db, """
            SELECT DISTINCT book_id AS id, ref, bible_book AS book, chapter
            FROM summaries.book_scripture ORDER BY id, book, chapter, ref
        """)
        themes = grouped(db, """
            SELECT DISTINCT book_id AS id, theme FROM summaries.book_themes ORDER BY id, theme
        """, column="theme")
        sources = grouped(db, """
            SELECT DISTINCT book_id AS id, gap_ordinal AS gap, source_title AS title,
                   source_url AS url, edition_note AS edition
            FROM corpus.gap_supplements ORDER BY id, gap, url
        """)
        authors = rows(db, """
            SELECT author AS name, count(*) AS works FROM corpus.books
            WHERE nullif(trim(author), '') IS NOT NULL GROUP BY author ORDER BY lower(author), author
        """)
        branches = rows(db, """
            SELECT branch AS id, label, description FROM ontology.branches ORDER BY ord
        """)
        topics = rows(db, """
            SELECT c.concept AS id, c.branch, c.description, coalesce(s.works_any, 0) AS works
            FROM ontology.concepts c LEFT JOIN ontology.concept_stats s USING (concept) ORDER BY c.ord
        """)
        profiles = grouped(db, """
            SELECT author AS id, concept AS topic, works FROM ontology.author_concepts
            WHERE weight > 0 QUALIFY row_number() OVER (PARTITION BY author ORDER BY weight DESC, concept) <= 8
            ORDER BY author, weight DESC, concept
        """)
        title_pages = dict(db.execute("SELECT book_id, text FROM corpus.passages WHERE ordinal = 1").fetchall())
        facets = rows(db, """
            SELECT facet, value, description FROM ontology.facet_values
            WHERE facet IN ('form', 'region', 'opponent') AND value <> 'none'
            ORDER BY facet, value
        """)
        related = grouped(db, """
            SELECT book_id AS id, other_id FROM ontology.work_similarity
            WHERE NOT same_author
            QUALIFY row_number() OVER (PARTITION BY book_id ORDER BY score DESC, other_id) <= 6
            ORDER BY book_id, score DESC, other_id
        """, column="other_id") if has_similarity else defaultdict(list)

    branch_counts = Counter(work["branch"] for work in works)
    for branch in branches:
        branch["works"] = branch_counts[branch["id"]]
    biographies = json.loads(BIOGRAPHIES.read_text(encoding="utf-8"))["profiles"]
    for author in authors:
        author["topics"] = profiles[author["name"]]
        author["biography"] = biographies.get(author["name"])

    for work in works:
        book_id = work["id"]
        work["eebo"] = web_url(work["eebo"])
        profile_year = work.pop("profile_year", None)
        work["year"] = profile_year if profile_year is not None else extract_year(
            title_pages.get(book_id), work["occasion"], work["description"], work["overview"]
        )
        work["sections"] = sections[book_id]
        work["references"] = references[book_id]
        work["themes"] = themes[book_id]
        work["related"] = related[book_id]
        work["sources"] = [
            {**source, "url": web_url(source["url"])} for source in sources[book_id]
        ]

    data = {
        "works": works, "authors": authors, "branches": branches, "topics": topics,
        "facets": facets, "passages": sum(work["passages"] or 0 for work in works),
    }
    generated = ROOT / ".generated"
    generated.mkdir(exist_ok=True)
    pending = generated / "catalog.tmp"
    with pending.open("w", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, separators=(",", ":"))
    pending.replace(generated / "catalog.json")
    print(f"Exported {len(works):,} works, {len(authors):,} authors, and {len(topics):,} subjects.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-dir", type=Path, default=ROOT / "databases" if (ROOT / "databases").is_dir() else ROOT.parent)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        with tempfile.TemporaryDirectory(prefix="puritas-release-") as directory:
            download(Path(directory))
            export(Path(directory))
    else:
        export(args.db_dir)


if __name__ == "__main__":
    main()
