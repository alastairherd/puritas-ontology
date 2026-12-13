# How the library was built

The library turns 7,117 works from the Project Puritas collection into three DuckDB databases and a static website. Code does most of the work. Language models do three jobs: summarising the works, classifying them by subject, and drafting author biographies. This page describes each stage and what the model work would have cost at pay-as-you-go API prices.

## 1. Text and passages

- **Download:** the public Project Puritas Google Drive collection was downloaded as EPUB files and checked against the Drive inventory.
- **Index:** each EPUB was split into passages, each tagged with the heading it falls under. The reviewed edition has 1,459,377 passages across 7,117 works and 365,765,932 catalogue words across the 7,113 classified works. Scripture references were detected in each passage, and a BM25 full-text index was built over the text. The result is `puritas.duckdb`.
- **Completeness audit:** every work was checked for missing pages, duplicated pages, non-Latin gaps and abrupt endings, and 1,233 gaps were recorded.
- **Gap recovery:** missing pages were looked for in other editions on the Christian Classics Ethereal Library, the Internet Archive and Regent College's rare-book scans. Regent's page images were transcribed by a model. A recovered passage was kept only if it could be aligned with the text around the gap, and 200 passed. They are stored in their own table, so the original passages stay as they were.

The [v3.0.0 review](../scripts/dedup/README.md) removed overlapping exports from 17 EPUBs and recovered 14,037 words from TCP. The passage map preserves earlier citations. Twelve source gaps remain in the revised texts.

## 2. Summaries

Each work has a one-line summary, an overview, its thesis, a map of its structure, its key claims, the opponents it argues against, its themes, audience and occasion, and the Scripture it expounds and cites. Every section has a summary, key points, its Scripture references, the people and books it discusses, and an anchor quotation, giving 142,831 sections in all. Sections of commentaries also record the verse range they explain.

- **Model:** Muse Ember 1.1 with high reasoning, called through Meta's API, read every work in full in December 2026. It replaced a first version made with DeepSeek V4.1 Flash and Luna 6. In a blind comparison on 10 works, the new summaries scored 4.35 out of 5 per section, against 3.17.
- **Passes:** works are split into sections of up to 5,000 words. One call reads up to 40 sections or 400,000 words. Longer works are read in several passes, and a final call combines the pass notes into the work's entry.
- **Anchors:** each section summary carries a short quotation from the section. In the original run, 96.0% were found in the section's text, word for word or with a small spelling difference, and each records the passage it comes from.
- **Checks:** every reply is validated. Each section needs a summary and each work an overview, and a reply that fails is asked again.

The corrected edition includes 3,275 regenerated sections and 612 isolated rereads. Every revised anchor occurs literally in its section. Three use replacement excerpts. The result is `puritas-summaries.duckdb`.

## 3. Subject ontology

- **Taxonomy:** the theme tags from the first summaries were grouped into a taxonomy drafted with Claude: 8 branches, 65 concepts, and facets for form, region, origin and opponents.
- **Trial:** the draft was tried on 300 works and 500 tags. A Claude reviewer graded 60 of each, and the taxonomy was revised from the grades.
- **Why one choice wasn't enough:** a single softmax choice forces candidates to compete for probability mass. High-confidence picks squeezed out secondary subjects — leaving 98.9% of confident v4 Snap works with none — and forced mutually exclusive choices where multiple opponents or nuanced distinctions mattered.
- **Multi-primitive scoring:** in v5, SubQ Snap 1.3 read each work's v4 summary (including its occasion and structural outline) and answered 87 independent questions in one call: 4 flat `choice` questions (main concept across all 65 subjects, form, region and origin), 65 independent `0–3` `score` rubrics for graded concept centrality, 14 independent `0–2` `score` rubrics for non-competing historical opponents, and 4 `0–3` reading-profile `score` axes (devotional/scholastic tone, polemical intensity, exegetical depth and pastoral register). That took 7,113 calls, 78.1 million input tokens and zero output tokens ($3.12 at list prices). Secondary coverage on previously Snap-only works rose from 1.1% to 79.1% (85.9% across the whole corpus), works with `region = 'unclear'` dropped from 328 to 15, and vague `other_opponent` tags dropped from 832 to 228.
- **Adjudication:** all 2,252 works where Snap v5's main concept differed from Ember's whole-text label — or where Snap had low confidence and its graded top scorer disagreed with its flat pick — were reviewed in batches by Muse Ember 1.1 (high reasoning), which saw the work's metadata, both prior candidates and Snap's top three graded concept scores. Ember kept Snap in 1,247 cases, kept its own earlier label in 767, and picked a third concept in 238 (4.2 million input tokens and 1.6 million output tokens, about $0.85 at list prices).
- **Derived data and similarity:** author profiles, author similarity, per-concept statistics, `work_concept_scores` (100,644 rows), `work_profiles` (7,113 works) and cross-author `work_similarity` (107,232 rows, weighted 0.65 concept-score cosine + 0.20 Scripture-book cosine + 0.15 reading-profile similarity) were computed locally in DuckDB without further model calls.

Ember reassessed the 17 corrected works using the v5 rubric. A [passage review](../scripts/dedup/review.tsv) retained opponent labels only when refutation was a main purpose of the work. The resulting `puritas-ontology.duckdb` records the evidence in `edition_review`. Cost figures below describe the original runs.

## 4. Author biographies

Claude Opus 5.5 (low effort), run through Claude Code, drafted a short biography for each of the 1,052 classified authors from their v4 work summaries plus biographies, funeral sermons and "Life of…" sections about them elsewhere in the library (122 authors matched across 329 references), citing the sources for each paragraph. Anything the model added from outside the library is kept apart and labelled on the site as unverified.

## 5. Website

The Astro site is generated from the three databases and published on GitLab Pages. Work pages display reading-profile meters and related cross-author works; work and section summaries are searchable with Pagefind; and an interactive treemap browser explores all 65 subjects and classified works by word count, including `Devotional ↔ Scholastic` and `Polemical intensity` colour modes. Works with a Text Creation Partnership transcription can be read on the site. Full-text search uses the downloaded corpus database.

## What it would have cost on the API

The model work came to about 772 million input tokens and 141 million output tokens. Nearly all of it is summarising, because every word of every work has to be read at least once.

| Job | Model | Input tokens | Output tokens | Pay-as-you-go cost |
| --- | --- | ---: | ---: | ---: |
| Summaries, 7,113 works | Muse Ember 1.1 | 682.7M | 138.9M | $96 |
| Ontology scoring (87 questions/work) | SubQ Snap 1.3 | 78.1M | — | $3 |
| Ontology adjudication (2,252 works) | Muse Ember 1.1 | 4.2M | 1.6M | $1 |
| Author biographies | Claude Opus 5.5 | 6.8M | 0.4M | $60 |
| **Total** | | **772M** | **141M** | **about $160** |

Prices are per million tokens at Meta's listed rates for Muse Ember 1.1 ($0.07 input and $0.35 output), and Anthropic's list price reported by Claude Code for Claude Opus 5.5 (cached prompt tokens are included in the input total). SubQ Snap 1.3 is $0.04 per million input tokens. Output tokens include Ember's reasoning, 70.6 million tokens. The first version of the summaries and ontology (DeepSeek V4.1 Flash, Luna 6 and Jev 1.14: 571 million input tokens) would have cost about $145. The coding work that built the pipeline and the site, done with coding agents, is not included.

## Subscriptions and APIs

This job reads far more than it writes. The first version of the summaries ran as a queue through the token allowances of OpenCode Go, Mistral Vibe and the ChatGPT plan behind Codex, picking up again each time an allowance renewed. The second version called Meta's API directly: at $0.07 per million input tokens, reading the whole 393 million word corpus with a reasoning model costs under $100. The v4 author profiles ran through a Claude subscription across its 5-hour allowances.
