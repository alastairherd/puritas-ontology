# How the library stores and finds a work

A **work** is a catalogue entry, such as a book, sermon, or tract. Every work has a unique ID. The catalogue stores it in `books.id`. Tables that store something about that same work use `book_id`. A **join** matches rows by that value so a reader can bring the different records together.

![The books table connects to passage, summary, section, Scripture, and topic records through the work ID](table-relationships.svg)

## What a row represents

| Table | One row represents |
| --- | --- |
| `books` | One catalogue work, with its title, author, and source information |
| `passages` | One numbered piece of the original text of a work |
| `summaries` | One work-level summary, where available |
| `sections` | One section summary and the range of passages it covers |
| `book_scripture` | One Scripture reference recorded for the work |
| `work_concepts` | One assignment of a subject to a work, with its primary or secondary role |
| `work_concept_scores` | One graded SubQ Snap concept centrality score (`≥ 0.50` on a `0–3` rubric) for a work |
| `work_profiles` | One work's four `0–3` reading-profile scores (devotional, polemical, exegetical, register) and inferred year |
| `work_similarity` | One precomputed similar-work pair weighted across concept scores, Scripture citations and reading profile |
| `concepts` | One subject in the ontology, such as assurance |
| `branches` | One broad group of subjects, such as Christ and salvation |

The **subject ontology** is the organised list of topics and how they are grouped. A work can be assigned several topics, and many works can share a topic. The `work_concepts` table stores the pairings. For example, *The Bruised Reed* has four rows with the same work ID.

| Topic | Role in *The Bruised Reed* |
| --- | --- |
| Assurance | Primary |
| Spiritual warfare | Secondary |
| Sanctification | Secondary |
| Christ's work | Secondary |

## How a search joins the tables

For “works on assurance that refer to Romans 8”, first find the work IDs assigned the primary topic `assurance` in `work_concepts`. Then find the work IDs in `book_scripture` with Bible book `romans` and chapter `8`. Keep the IDs on both lists and look up their titles in `books`.

*The Bruised Reed* is on both lists. *Crumbs of Comfort* appears in the first search because assurance is its primary topic. *A Divine Cordial* appears in the Scripture search because it references Romans 8. Its primary topic is providence. The comparison uses work IDs, so it can distinguish different catalogue entries with the same title.

With all three release files in `databases/`, run this example in DuckDB:

```sql
ATTACH 'databases/puritas.duckdb' AS corpus (READ_ONLY);
ATTACH 'databases/puritas-summaries.duckdb' AS summaries (READ_ONLY);
ATTACH 'databases/puritas-ontology.duckdb' AS ontology (READ_ONLY);

WITH topic_matches AS (
    SELECT DISTINCT book_id
    FROM ontology.work_concepts
    WHERE concept = 'assurance' AND role = 'primary'
), scripture_matches AS (
    SELECT DISTINCT book_id
    FROM summaries.book_scripture
    WHERE bible_book = 'romans' AND chapter = 8
)
SELECT b.id, b.title, b.author
FROM topic_matches t
JOIN scripture_matches s USING (book_id)
JOIN corpus.books b ON b.id = t.book_id
ORDER BY b.author, b.title;
```

A match tells you which work to open. The Scripture index records references at work level, so consult the passage to see how the author uses it.

## How a section opens the original text

A single section can cover several passage rows. In *The Bruised Reed*, section 5 describes the main exposition of Matthew 12:20 and covers passages 16–141. The section row stores the first and last passage numbers. The text lookup keeps the same work ID and reads the passage rows within that inclusive range.

![Section 5 in the summaries database selects passage 16 through passage 141 for the same work ID in the text database](section-passages.svg)

```sql
SELECT p.ordinal, p.heading, p.text
FROM summaries.sections s
JOIN corpus.passages p
    ON p.book_id = s.book_id
    AND p.ordinal BETWEEN s.first_passage AND s.last_passage
WHERE s.book_id = '1rB0kvbvxpWkxf6K-6WvY_iKAe7VD-PvW'
  AND s.ordinal = 5
ORDER BY p.ordinal;
```

The catalogue also links to the Project Puritas edition and to Early English Books Online where available. Recovered gap text is stored separately with its own source information so the original passage numbers stay usable. For the JSON query tool and a workflow for agents, see the [research guide](../../AGENTS.md).

## How the volumes were counted

The README diagrams describe the earlier edition before the v3.0.0 text corrections. They count words as runs of non-space characters. The source figure is the sum of `books.words` in the summaries database, covering 7,117 works. The summary figure combines the work summary fields (one-line summary, overview, thesis, argument, themes, audience, Scripture and notable points) with every section summary and its key points. Section headings are excluded because they are copied from the source. The ontology figure counts one label for each row in `work_concepts` (subjects) and `work_facets` (form, region, origin and opponents). The 107 defined terms are the 65 subject concepts and 42 facet values. Reading times assume 250 words a minute and a 2,000-hour working year.

```sql
ATTACH 'puritas-summaries.duckdb' AS s (READ_ONLY);
ATTACH 'puritas-ontology.duckdb' AS o (READ_ONLY);
CREATE MACRO wc(x) AS coalesce(len(regexp_extract_all(x, '\S+')), 0);

SELECT
  (SELECT sum(words) FROM s.books) AS source_words,
  (SELECT sum(wc(one_line) + wc(overview) + wc(thesis) + wc(argument) + wc(themes)
            + wc(audience) + wc(scripture) + wc(notable)) FROM s.summaries)
  + (SELECT sum(wc(summary) + wc(key_points)) FROM s.sections) AS summary_words,
  (SELECT count(*) FROM o.work_concepts) + (SELECT count(*) FROM o.work_facets) AS ontology_labels;
```

### Tokens

Tokens were counted with the `o200k_base` tokenizer from the `tiktoken` package. A random sample of 30,000 passages averaged 1.31 tokens a word, which puts the 392.9 million words of source text at about 513 million tokens. The summaries (8.9 million tokens) and the ontology (400,000 tokens) were counted in full. The ontology count covers one line per work with its ID, title, author, main subject, secondary subjects and facets. The King James Bible is the Project Gutenberg text (eBook 10) without the Gutenberg header, licence or verse numbers: about 790,000 words and 1.05 million tokens.
