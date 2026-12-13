# Structural deduplication trial

This is a local tool for the private Puritan Library workspace. It needs the original EPUBs, the three local databases, the root Python extractor and v4 index builder, and the matching DuckDB FTS extension in `.duckdb-extensions`. The public release alone lacks some of these inputs. The scripts never publish anything. Use a fresh output directory for each run.

## Reviewed edition · v3.0.0

The trial below documents intermediate results. After TCP recovery the 17 works contain 18,876,241 words. The released catalogue contains 365,765,932 words across 7,113 classified works. All 7,117 works together have 1,459,377 passages and 142,831 sections.

[Review decisions](review.tsv) give the TCP identifiers, revised passage numbers and evidence for the 17 works. The review kept five opponent labels across four works. A passing disagreement alone was insufficient. For older passage citations use `passages BOOK_ID --from ORDINAL --limit 1 --original-ordinals` in the query tool.

After verifying the recovery run, copy its corpus and summaries databases into a fresh edition’s `databases/` directory. Run `python "$scripts/adopt.py" "$out" "$edition"` with the recovery and edition directories. This checks the two copies, applies the reviewed decisions to a fresh ontology, recomputes derived counts and author similarities, and writes `SHA256SUMS`. The release includes the decisions in `edition_review`.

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

## Recovery and fresh summaries

The second trial lives in `Research/dedup-trial/recovered`. It builds on the validated deduplication run. Its edition audit reports recovered catalogue words and freshly generated sections. The TCP order scores still describe the retained original containers. A separate comparison covers the restored material.

Four failed exports interrupted the original EPUBs. In the matching TCP editions, the parent divisions contain the following material outside their surviving child divisions.

* [Attersoll on Numbers](https://github.com/textcreationpartnership/A22507) has a heading, 42 paragraphs on printed pages 1–14 with 102 marginal notes, and a closing FINIS before the errata. The introduction occupies passages 38–92. The first chapter starts at 93.
* [Poole, volume 1](https://github.com/textcreationpartnership/A55363) has the heading for his English Synopsis. [Roberts](https://github.com/textcreationpartnership/A57385) has the heading for Book III on printed page 191.
* [Mayer, volumes 2–4](https://github.com/textcreationpartnership/A88989) has no direct text in the parent division. The repair removes the server response and adds no words.

The converter preserves TCP spelling, italics, glyphs and marginalia. It joins line breaks within words and marks illegible text with the TCP extent. The new material can differ in spelling from the surrounding Project Puritas transcription. Each insertion has a TCP identifier and division number. Reversing these edits restores the input to the original deduplication manifest. The old citation map is recomputed from the positions of the retained containers so an old citation never includes a newly added segment.

`verify_recovery.py` independently compares all visible additions with the direct TCP text, checks the corresponding passage text, checks longer blocks for prior occurrences under spelling normalisation, and checks the marked page gaps against the same editions. The trial does not supply material the TCP witnesses lack. Its seven affected incomplete editions retain 11 page-gap markers covering at least 20 pages and one illegible paragraph.

### Reproduction in the private workspace

Use the original local Python pipeline with DuckDB 2.0.1 and lxml 6.2.0. The four Ember commands below transmit text or summaries to Meta using the library's existing configured account. Check account pricing and limits before another run. The local cache contains private source-derived data. Keep it outside the checkout. A completed run can be inspected without network access.

```bash
scripts=astro-site/scripts/dedup
trial="$PWD/Research/dedup-trial"
out="$trial/new-recovery"
python "$scripts/recover.py" . "$trial/validated" "$out" "$trial/tcp"
python "$scripts/verify_recovery.py" . "$out" "$trial/tcp"
python "$scripts/index_trial.py" . "$out" corpus
python "$scripts/refresh.py" . "$out" all
python "$scripts/reread.py" . "$out"
python "$scripts/refine.py" . "$out"
python "$scripts/reassess.py" . "$out"
python "$scripts/rebuild.py" . "$out" summaries
python "$scripts/rebuild.py" . "$out" ontology
python "$scripts/verify.py" . "$out"
```

The summary run uses the library's v4.2 and commentary v4.3c prompts with Muse Ember 1.1. Each section gets a source check. A fuzzy or absent match or a summary flagged for length triggers an isolated reread. The final entry uses the checked sections in order. The importer locates each quotation literally in a passage in its own section. An unresolvable quotation becomes a continuous source excerpt recorded in `excerpt_anchors`. These are short text locators. Every section still has its own model summary.

A second assessment applies the v5 rubric to the title page and the book and section summaries with the first classification withheld. The usual v5 aggregation and similarity builder runs against the new results. In the trial, the 17 revised works have source `ember_v5_trial`. The original Snap scores and rechecks for the other works are retained. Ember's confidence estimates need separate interpretation from Snap probabilities. `classifications.csv` compares the two readings and previous catalogue labels. The summaries and judgements are research aids. A matching quotation alone cannot establish the accuracy of every claim.

The package needs the private workspace's pipeline scripts, its model configuration, and its saved v5 inputs. The reviewed edition adds the final classification step described above.

### Classification review

The whole-book and rubric readings disagreed on Baxter’s main subject. In [A Christian Directory](https://drive.google.com/file/d/1E_JoYQcS41N2LJuYDCqx5c64SRbI3CE5/view), passages 1, 2 and 4, Baxter explains that he treats practical directions as answers to implied cases of conscience. The trial uses `conscience_casuistry` as primary and keeps `general_divinity` as secondary. This source review is bound to the passage text, is recorded in the audit, and has no assigned probability. The assessment scores are retained for comparison.

For Prynne the rubric selected treatise on the strength of the chronological argument, while the whole-book reading favoured controversial tract. Lightfoot’s collected works include translations despite the overall original-English label. Vermigli’s region refers to the English readership of the translation. The final decisions are recorded in the review table above.
