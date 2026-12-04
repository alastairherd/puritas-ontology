# How the library was built

The library turns 7,117 works from the Project Puritas collection into three DuckDB databases and a static website. Code does most of the work. Language models do three jobs: summarising the works, classifying them by subject, and drafting author biographies. This page describes each stage and what the model work would have cost at pay-as-you-go API prices.

## 1. Text and passages

- **Download:** the public Project Puritas Google Drive collection was downloaded as EPUB files and checked against the Drive inventory.
- **Index:** each EPUB was split into passages, each tagged with the heading it falls under. This gave 1.57 million passages and 393 million words. Scripture references were detected in each passage, and a BM25 full-text index was built over the text. The result is `puritas.duckdb`.
- **Completeness audit:** every work was checked for missing pages, duplicated pages, non-Latin gaps and abrupt endings, and 1,233 gaps were recorded.
- **Gap recovery:** missing pages were looked for in other editions on the Christian Classics Ethereal Library, the Internet Archive and Regent College's rare-book scans. Regent's page images were transcribed by a model. A recovered passage was kept only if it could be aligned with the text around the gap, and 200 passed. They are stored in their own table, so the original passages stay as they were.

## 2. Summaries

Each work has a one-line summary, an overview, its thesis, the course of its argument, its themes and audience, and its Scripture references. Every section also has a summary and key points, giving 84,143 sections in all.

- **Passes:** works up to 60,000 words were summarised in a single call. Longer works were summarised in chunks, and the chunk notes were then combined. Luna 6 has a 1 million token context, so it read works of up to 550,000 words in one pass.
- **Anchors:** each section summary carries a short quotation from the section, checked word for word against the passages. This ties every section summary to the passages it covers.
- **Models:** most works were summarised with DeepSeek V4.1 Flash on OpenCode Go. Large works went to Luna 6 through Codex, and some of the largest ran on DeepSeek V4.1 Flash through Mistral Vibe.

The result is `puritas-summaries.duckdb`.

## 3. Subject ontology

- **Taxonomy:** the 53,511 theme tags from the summaries were grouped into a taxonomy drafted with Claude: 8 branches, 65 concepts, and facets for form, region, origin and opponents.
- **Trial:** the draft was tried on 300 works and 500 tags. A Claude reviewer graded 60 of each, and the taxonomy was revised from the grades.
- **Classification:** Jev 1.14, a decision model on OpenCode Go, classified every work in two steps. It picked the branch and facets first, then the concept within each likely branch. That took 14,223 calls and 27.5 million input tokens.
- **Re-check:** 3,576 works where Jev's combined confidence was below 0.7 were re-checked by DeepSeek V4.1 Flash on Mistral Vibe.
- **Derived data:** author profiles, similar authors and per-concept statistics were then computed in DuckDB without further model calls.

The result is `puritas-ontology.duckdb`.

## 4. Author biographies

Terra 6.1, run through Codex, drafted a short biography for each of the 1,053 authors from the summaries of their works in the library, citing the works for each paragraph. Anything the model added from outside the library is kept apart and labelled on the site as unverified.

## 5. Website

The Astro site is generated from the three databases and published on GitLab Pages. Work and section summaries are searchable with Pagefind. Works with a Text Creation Partnership transcription can be read on the site. Full-text search uses the downloaded corpus database.

## What it would have cost on the API

The model work came to about 571 million input tokens and 19 million output tokens. Nearly all of it is summarising, because every word of every work has to be read at least once.

| Job | Model | Input tokens | Output tokens | Pay-as-you-go cost |
| --- | --- | ---: | ---: | ---: |
| Summaries, 6,247 works | DeepSeek V4.1 Flash | 344.7M | 12.8M | $119 |
| Summaries, 866 works | Luna 6 | 185.0M | 5.5M | $21 |
| Ontology classification | Jev 1.14 | 27.5M | — | $1 |
| Ontology re-check, 3,576 works | DeepSeek V4.1 Flash | 8.7M | 0.9M | $4 |
| Author biographies | Terra 6.1 | 5.0M | 0.2M | $5 |
| **Total** | | **571M** | **19.4M** | **about $150** |

Prices are per million tokens at standard pay-as-you-go rates: DeepSeek V4.1 Flash $0.30 input and $1.20 output, Luna 6 $0.10 and $0.50, Terra 6.1 $1 and $5, and Jev $0.042 input. Trial runs and the gap-page transcriptions add a little more. The coding work that built the pipeline and the site, done with coding agents, is not included.

## Why subscriptions instead of the API

This job reads far more than it writes: about 30 input tokens for every output token. Per-token pricing grows with the size of the corpus, so a 393 million word collection is expensive to process even with a cheap model.

OpenCode Go, Mistral Vibe and the ChatGPT plan behind Codex each come with a token allowance that renews on a schedule. The summaries ran as a queue that worked through each allowance and picked up again after it renewed. Spread across the three plans, the whole corpus was summarised within allowances that were already paid for. The only per-token charges were $1.29 for the Jev classification and its trials, and less than a euro for a handful of works run on the Mistral API.
