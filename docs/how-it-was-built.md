# How the library was built

The library turns 7,117 works from the Project Puritas collection into three DuckDB databases and a static website. Code does most of the work. Language models do three jobs: summarising the works, classifying them by subject, and drafting author biographies. This page describes each stage and what the model work would have cost at pay-as-you-go API prices.

## 1. Text and passages

- **Download:** the public Project Puritas Google Drive collection was downloaded as EPUB files and checked against the Drive inventory.
- **Index:** each EPUB was split into passages, each tagged with the heading it falls under. This gave 1.57 million passages and 393 million words. Scripture references were detected in each passage, and a BM25 full-text index was built over the text. The result is `puritas.duckdb`.
- **Completeness audit:** every work was checked for missing pages, duplicated pages, non-Latin gaps and abrupt endings, and 1,233 gaps were recorded.
- **Gap recovery:** missing pages were looked for in other editions on the Christian Classics Ethereal Library, the Internet Archive and Regent College's rare-book scans. Regent's page images were transcribed by a model. A recovered passage was kept only if it could be aligned with the text around the gap, and 200 passed. They are stored in their own table, so the original passages stay as they were.

## 2. Summaries

Each work has a one-line summary, an overview, its thesis, a map of its structure, its key claims, the opponents it argues against, its themes, audience and occasion, and the Scripture it expounds and cites. Every section has a summary, key points, its Scripture references, the people and books it discusses, and an anchor quotation, giving 147,308 sections in all. Sections of commentaries also record the verse range they explain.

- **Model:** Muse Ember 1.1 with high reasoning, called through Meta's API, read every work in full in December 2026. It replaced a first version made with DeepSeek V4.1 Flash and Luna 6. In a blind comparison on 10 works, the new summaries scored 4.35 out of 5 per section, against 3.17.
- **Passes:** works are split into sections of up to 5,000 words. One call reads up to 40 sections or 400,000 words. Longer works are read in several passes, and a final call combines the pass notes into the work's entry.
- **Anchors:** each section summary carries a short quotation from the section. 96.0% are found in the section's text, word for word or with a small spelling difference, and each records the passage it comes from.
- **Checks:** every reply is validated. Each section needs a summary and each work an overview, and a reply that fails is asked again.

The result is `puritas-summaries.duckdb`.

## 3. Subject ontology

- **Taxonomy:** the theme tags from the first summaries were grouped into a taxonomy drafted with Claude: 8 branches, 65 concepts, and facets for form, region, origin and opponents.
- **Trial:** the draft was tried on 300 works and 500 tags. A Claude reviewer graded 60 of each, and the taxonomy was revised from the grades.
- **Classification:** SubQ Snap 1.3, a decision model, classified every work from its summary in two steps. It picked the branch and facets first, then the concept within each likely branch. That took 14,534 calls and 24.9 million input tokens.
- **Re-check:** for the 4,542 works where Snap's combined confidence was below 0.7, the classification Ember made while reading the whole text is used instead.
- **Derived data:** author profiles, similar authors and per-concept statistics were then computed in DuckDB without further model calls.

The result is `puritas-ontology.duckdb`.

## 4. Author biographies

Claude Opus 5.5 (low effort), run through Claude Code, drafted a short biography for each of the 1,052 classified authors from their v4 work summaries plus biographies, funeral sermons and "Life of…" sections about them elsewhere in the library (122 authors matched across 329 references), citing the sources for each paragraph. Anything the model added from outside the library is kept apart and labelled on the site as unverified.

## 5. Website

The Astro site is generated from the three databases and published on GitLab Pages. Work and section summaries are searchable with Pagefind, and an interactive treemap browser explores all 65 subjects and classified works by word count. Works with a Text Creation Partnership transcription can be read on the site. Full-text search uses the downloaded corpus database.

## What it would have cost on the API

The model work came to about 714 million input tokens and 139 million output tokens. Nearly all of it is summarising, because every word of every work has to be read at least once.

| Job | Model | Input tokens | Output tokens | Pay-as-you-go cost |
| --- | --- | ---: | ---: | ---: |
| Summaries, 7,113 works | Muse Ember 1.1 | 682.7M | 138.9M | $96 |
| Ontology classification | SubQ Snap 1.3 | 24.9M | — | $1 |
| Author biographies | Claude Opus 5.5 | 6.8M | 0.4M | $60 |
| **Total** | | **714M** | **139M** | **about $157** |

Prices are per million tokens at Meta's listed rates for Muse Ember 1.1 ($0.07 input and $0.35 output), and Anthropic's list price reported by Claude Code for Claude Opus 5.5 (cached prompt tokens are included in the input total). SubQ Snap 1.3 is $0.04 per million input tokens. Output tokens include Ember's reasoning, 69.2 million tokens. The first version of the summaries and ontology (DeepSeek V4.1 Flash, Luna 6 and Jev 1.14: 571 million input tokens) would have cost about $145. The coding work that built the pipeline and the site, done with coding agents, is not included.

## Subscriptions and APIs

This job reads far more than it writes. The first version of the summaries ran as a queue through the token allowances of OpenCode Go, Mistral Vibe and the ChatGPT plan behind Codex, picking up again each time an allowance renewed. The second version called Meta's API directly: at $0.07 per million input tokens, reading the whole 393 million word corpus with a reasoning model costs under $100. The v4 author profiles ran through a Claude subscription across its 5-hour allowances.
