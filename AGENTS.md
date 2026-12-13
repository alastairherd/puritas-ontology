# Researching with Puritan Library

Use the ontology to shortlist sources for the reader's question. Check work and section summaries to see what each candidate covers, then consult the relevant passages and source edition. Explain why each work is worth following up, especially when several authors treat the same question differently.

## Set up the database tools

From this repository's root, download the datasets from the [v3.0.0 release](https://github.com/alastairherd/puritas-ontology/releases/tag/v3.0.0) into `databases/`. If you already have them, pass `--db-dir PATH` before the subcommand. The commands use uv to run Python with DuckDB 2.0.1, open the databases read-only, and return JSON. The Astro site does not need to be running.

```sh
gh release download v3.0.0 --repo alastairherd/puritas-ontology --pattern '*.duckdb' --dir databases
uv run --script scripts/query_library.py --help
```

Only the ontology database is needed to list topics or shortlist works by subject, author, or form. Adding a Scripture filter uses the summaries database. Passage reading uses the corpus database, and the `book` command uses both the corpus and summaries.

Keep the three databases on the same release. In v3.0.0, 17 works have revised passage and section numbers. For a passage citation from the earlier edition use `passages BOOK_ID --from ORDINAL --limit 1 --original-ordinals`. It reports the original text and current passage numbers. For old section references, check the heading and text again.

## Go from a question to the sources

1. **Find a concept.** Get the concept IDs, descriptions, and work counts. Choose by description when the reader's terms differ from the taxonomy.
   ```sh
   uv run --script scripts/query_library.py topics
   ```
2. **Shortlist works.** Use a primary concept first, then add `--include-secondary` if the subject may be treated within a work on a different main topic. Combine with a canonical Scripture book and chapter, author, or form as needed. If a combined query is too narrow, relax one filter at a time.
   ```sh
   uv run --script scripts/query_library.py works --concept assurance --include-secondary --scripture-book romans --chapter 8 --limit 8
   ```
3. **Inspect a candidate.** Replace the example ID with a `book_id` from the shortlist. The work overview and section summaries can help you select a section. Each section gives the first and last passage ordinals. Page through more sections with `book --from SECTION_ORDINAL`.
   ```sh
   uv run --script scripts/query_library.py book 1Hafjxl6sgdI9_mpC3g15geYba7ZMO1Ic
   ```
4. **Check the passage.** Start at the section's `first_passage` and stay within its range. The text is searchable transcription, and long entries are capped at 6,000 characters by this command. If a result has `truncated: true`, use direct SQL for the complete passage. Cite the author, work, section or passage ordinal, and the Project Puritas edition or EEBO link returned by `book`. Check the edition for quotations or when the completeness audit flags missing pages.
   ```sh
   uv run --script scripts/query_library.py passages 1Hafjxl6sgdI9_mpC3g15geYba7ZMO1Ic --from 1 --limit 2
   ```

Use the generated classifications and summaries to find candidates. Verify interpretations and quotations against the indexed text and the source edition. A Scripture match means the reference was detected for the work, so check the relevant section before calling the work an exposition of that passage.

## Database reference

| Database | Tables useful for research |
| --- | --- |
| `puritas-ontology.duckdb` | `branches`, `concepts`, `works`, `work_concepts`, `work_concept_scores`, `work_facets`, `work_profiles`, `work_similarity`, `author_concepts`, `author_similarity` |
| `puritas-summaries.duckdb` | `summaries`, `sections`, `book_scripture`, `section_scripture`, `book_themes` |
| `puritas.duckdb` | `books`, `passages`, `book_completeness`, `book_gaps`, `gap_supplements`, `passage_map` |

The summaries were written by Muse Ember 1.1 (high reasoning), which read each work in full (December 2026, prompt v4).
- **`summaries`** has one row per work:
  - `one_line`, `overview`, `thesis`
  - `structure`: a map of section ranges
  - `key_claims`
  - `opponents`: who the work argues against, and on what point
  - `themes`, `audience`, `occasion`
  - `scripture_expounded`, `scripture_cited`
  - `notable`, `confidence`, `warnings`
  - `argument` and `scripture` are compatibility fields built from `structure` and the two Scripture lists.
- **`sections`** has one row per section:
  - `section_type`, `summary`, `key_points`
  - `scripture`, plus `scripture_found`: whether the reference's numbers are printed in the section
  - `people_and_works`
  - `anchor`, a short quotation from the section, with `anchor_match` (exact, short, fuzzy or none) and `anchor_passage`, the passage that contains it
  - for commentaries, `expounds`: the verse range the section explains, with `expounds_found`
- **`book_scripture.kind`** separates the passages a work expounds from those it only cites.
- **`section_scripture`** lists every section-level reference, so you can find where a verse is discussed.

Join using `book_id`, which corresponds to `puritas.duckdb`'s `books.id`. Use `https://drive.google.com/file/d/BOOK_ID/view` for the Project Puritas edition. The `books.eebo_url` column provides an EEBO source where available. Recovered gap text has its own source and edition information in `gap_supplements`.

For a complete passage, open `puritas.duckdb` read-only and bind its work ID and ordinal:

```sql
SELECT heading, text FROM passages WHERE book_id = ? AND ordinal = ?;
```
