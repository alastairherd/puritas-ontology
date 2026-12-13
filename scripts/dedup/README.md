# Structural deduplication trial

This is a local tool for the private Puritan Library workspace. It needs the original EPUBs, the three local databases, the root Python extractor and v4 index builder, and the matching DuckDB FTS extension in `.duckdb-extensions`. The public release alone lacks some of these inputs. The scripts never publish anything. Use a fresh output directory for each run.

## Trial results

The pilot used Adams on 2 Peter, Baxter’s *Christian Directory* and Gouge on Hebrews. All three passed exact reconstruction, mapped every text segment and agreed with the top-level TCP division counts. Across 7,117 files the trial corrected 17 and left the passage rows of 7,100 unchanged. The affected works went from 46,036,754 to 18,862,204 catalogue words. Across the 7,113 classified works, the total fell from 392,926,445 to 365,751,895. The full corpus has 1,459,322 passages.

All 555,915 original segments in the changed books map to identical text. Of 448,368 sampled phrases matched between the TCP and corrected files, 448,227 occur in order. Four 2,000-word windows in Hammond’s Greek index lacked qualifying English samples. The entire container including 3,021 index entries passed the byte comparison. Attersoll, Mayer volumes 2–4, Poole volume 1 and Roberts each contain a pre-existing gateway timeout and have more retained containers than TCP top-level divisions. Those source issues remain.

The local metadata projection preserved 3,064 section summaries in the affected books and used 252 labelled excerpts elsewhere. See [the per-edition audit](editions.csv) for details.

## Run

Run these commands from the parent of the Astro checkout. Keep all stages outside Git. For each identifier in [tcp.sha256](tcp.sha256) the reference XML is available from the Text Creation Partnership at `https://raw.githubusercontent.com/textcreationpartnership/ID/master/ID.xml`. Place the XML files in the reference directory. The downloaded files for the first trial live under `Research/dedup-trial/tcp`.

```bash
scripts=astro-site/scripts/dedup
tcp="$PWD/Research/dedup-trial/tcp"
run="$PWD/Research/dedup-repeat"
(cd "$tcp" && sha256sum --check "$OLDPWD/$scripts/tcp.sha256")
uv run --no-project --with duckdb==2.0.1 --with lxml==6.2.0 python -m unittest discover -s "$scripts"
uv run --script "$scripts/trial.py" . "$run/pilot" --tcp "$tcp" --only A00665 A26892 A41670
```

Inspect the pilot report, especially source order and the correspondence between retained pages and TCP top-level divisions. After a successful pilot, run the whole scan and build fresh local indexes.

```bash
uv run --script "$scripts/trial.py" . "$run/full" --tcp "$tcp"
uv run --script "$scripts/index_trial.py" . "$run/full" corpus
uv run --script "$scripts/index_trial.py" . "$run/full" metadata
uv run --script "$scripts/verify.py" . "$run/full"
```

The original trial's completed directory is `Research/dedup-trial/validated`. Use the three databases in that directory together. Switching back to the original database directory restores the old view. No source files need to be replaced.

## What the checks establish

* The scanner checks the Project Puritas `EPUB/text.xhtml` member in each catalogue file. Only the known multi-page export structure is eligible. A complete standalone division must occur uniquely inside an earlier retained page. Comparison includes tags, punctuation, notes, gaps and headings. Only leading spaces on lines are ignored. Extra material outside the division prevents a match. Inter-page material survives.
* The ordinary rule leaves identical sibling exports alone. Eight reviewed pairs in Lightfoot and Mayer have byte-identical adjacent pages and matching single-child parent divisions in the TCP source. The exceptions are bound to the original XHTML hashes and checked against the XML in [trial.py](trial.py). For example, Mayer's Job commentary is wrapped in a second division for Job. The three occurrences of the bookplate remain separate.
* For each omitted page the manifest records source and destination offsets, the retained division, its checksum and compressed indentation widths. `structure.restore` takes the cleaned XHTML and that manifest. It must reproduce the original XHTML byte for byte. Non-text ZIP members must match exactly when decompressed. ZIP compression and archive offsets can differ. A second pass must leave the cleaned document unchanged.
* The TCP check samples five-word sequences at intervals of 25 words, ignores notes, normalises some spelling variants and measures the longest ordered sequence of unambiguous hits. At least 100 hits and 97% in order are required. The score describes matched probes only. It cannot establish that the original transcription was complete. Inspect the unmatched 2,000-word windows and root-count differences in the report.
* The extractor runs again on each corrected EPUB. The old and new passage sequences are checked segment by segment. The corpus builder independently compares the two databases using the resulting map and checks coverage. The verifier checks retained page hashes in order, source supplements, unchanged passage fingerprints, section ranges, catalogue totals and search coverage.
* Only files with changed text are staged under `Project Puritas/`. Never replace the entire original folder with this subset. The new corpus database includes every work. Unrelated books retain their original passage rows. The four very short entries omitted from the ontology remain in the corpus.

## Read the outputs

`report.json` contains checksums, counts and source comparisons. `audit/BOOK_ID.json` contains reconstruction instructions and `audit/BOOK_ID.csv` maps each old passage to one or more new passage and segment ranges. `editions.csv` gives the title-by-title results. `joins.csv` contains source excerpts for private review. Its page numbers refer to one-based EPUB containers, not printed folios. `verified.json` records the completed checks.

For example, read original Adams passage 8867 from the trial database.

```bash
uv run --script astro-site/scripts/query_library.py --db-dir "$run/full/databases" \
  passages 1QcVqHLEligv8b-i93jT2ecxJSZz1kPBv --from 8867 --limit 1 --original-ordinals
```

The result identifies current passage 4002. Omitting the flag uses current ordinals. On a database without a mapping, or an unaffected book, the original query still works.

## Limits of the trial

The metadata step uses local data only. It retains a section summary only when every segment still maps to a contiguous range with both boundaries intact. Where a range changes, it supplies a labelled opening excerpt. `retained_sections` links reused section numbers. The book-level model prose, conceptual labels, similarity scores and profiles are inherited. Obsolete structure links are suppressed for the corrected books. Existing warnings refer to the original files. Author and concept word totals, section-level reference lookups and search indexes are rebuilt.

A publication run would need fresh model summaries, classification review and a decision on the inherited source gaps. The trial does not change the release URLs, deployed site, existing databases or source EPUBs. It does not address near-duplicates, repetitions within a single export, or shared material across editions.
