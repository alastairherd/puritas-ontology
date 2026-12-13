# Puritan Library

**[Browse the catalogue →](https://alastairherd.github.io/puritas-ontology/)** Search the works and read summaries and EEBO transcriptions in your browser.

When I found the Project Puritas collection, I was excited to have thousands of early modern theological works in one place. Then I wondered where to start. Reading the whole collection would be a full-time job for well over a decade.

I built the subject ontology to give myself a way through the collection. For devotional reading or theological research, I can start with a question about assurance or a chapter like Romans 8, find relevant works even when I have no title in mind, and use the summaries to decide where to read more.

An AI agent can follow the same process. Give it a question and it can use the ontology and Scripture index to build a shortlist, then check the summaries and passages to explain which sources are worth reading and why.

This repository contains the Astro catalogue and its build scripts. [How the library was built](docs/how-it-was-built.md) explains each stage, the models used, and what the model work would have cost on the API. The [DuckDB release](https://github.com/alastairherd/puritas-ontology/releases/tag/v3.0.0) includes the full-text passage index, summaries, and subject classifications for local reading and analysis.

Version 3.0.0 [corrects overlapping exports in 17 EPUBs](scripts/dedup/README.md) and restores 14,037 words from TCP. The 7,113 classified works contain 365,765,932 words. The full collection has 7,117 works, 1,459,377 passages and 142,831 sections.

Use all three databases from the same release. To look up an earlier passage citation, add `--original-ordinals` to the `passages` command. Section numbers in the 17 revised works have changed. See the [review decisions](scripts/dedup/review.tsv) for the passages behind their classifications.

## From the collection to a shortlist

The diagrams and ratios in this section illustrate the earlier edition, before the text corrections.

The collection is too large to read straight through. Each layer of the library condenses the one beneath it. The summaries are about 1/66 the length of the source text, and the ontology reduces each work to about six labels. You can start with a subject label, use the summaries to choose what to read, and then go to the original passages.

![Squares drawn to scale: 392.9 million words of source text, 5.9 million words of summaries, and 40,786 ontology labels shown as a dot](docs/data-model/condensing-library.svg)

The same steps apply to one work. *The Bruised Reed* runs to 37,603 words, its summaries to 509, and the ontology gives it six labels.

![The Bruised Reed condensed from 37,603 words to 509 summary words and six labels, with Assurance as its main subject](docs/data-model/condensing-one-work.svg)

For a language model, the scale is clearer in tokens. The source text would fill about 513 context windows of 1 million tokens each, and the whole King James Bible would take up about one. The library is roughly 490 King James Bibles long. The summaries would need about nine windows. The full subject classification, with every work's ID, title and author, fits in one window. That is why an AI agent starts with the ontology, then reads summaries and passages only for the works on its shortlist.

![513 squares for the source text, one of them the size of the King James Bible; nine squares for the summaries; and the ontology inside a single square](docs/data-model/context-windows.svg)

The [data model guide](docs/data-model/README.md#how-the-volumes-were-counted) explains how these figures were counted.

## How the data fits together

Each work has a unique ID. The text database stores the catalogue entry and original passages. The summaries file describes the work and its sections, and the subject ontology records what the work is about. All three use the same ID, shortened to `1rB0…` in this example.

![Three database records for The Bruised Reed, connected by the same work ID](docs/data-model/work-records.svg)

Say you want works about **assurance** that refer to **Romans 8**. The library looks up each condition in a different table and keeps the work IDs present in both sets of results. Here is a sample from the released data.

![Sample results for Assurance and Romans 8, with The Bruised Reed appearing in both lists](docs/data-model/shortlist.svg)

The [table diagrams and runnable DuckDB example](docs/data-model/README.md) show how those lookups work and how a section points to the original passages.

## Download the databases

| File | Size | Contents |
| --- | ---: | --- |
| [puritas.duckdb](https://github.com/alastairherd/puritas-ontology/releases/download/v3.0.0/puritas.duckdb) | 1.58 GB | Catalogue, full-text passage index, completeness audit, and recovered gap material |
| [puritas-summaries.duckdb](https://github.com/alastairherd/puritas-ontology/releases/download/v3.0.0/puritas-summaries.duckdb) | 438.05 MB | Work and section summaries, themes, and Scripture references |
| [puritas-ontology.duckdb](https://github.com/alastairherd/puritas-ontology/releases/download/v3.0.0/puritas-ontology.duckdb) | 29.63 MB | Subject branches and concepts, work classifications, reading profiles, work similarity, and author profiles |

Download all three with GitHub CLI, or use the individual links above.

```sh
gh release download v3.0.0 --repo alastairherd/puritas-ontology --pattern '*.duckdb' --dir ./databases
```

Open a file read-only with DuckDB. For example, using [uv](https://docs.astral.sh/uv/) and the DuckDB version used for the snapshot:

```sh
uv run --with duckdb==2.0.1 python -c 'import duckdb; db = duckdb.connect("databases/puritas-ontology.duckdb", read_only=True); print(db.sql("SELECT branch, label FROM branches ORDER BY ord").fetchall())'
```

## Search the full text

The website searches the summaries, not the full text. To search the full text, download `puritas.duckdb` and query its search index locally. This example ranks passages that mention "smoking flax":

```sh
uv run --with duckdb==2.0.1 python - <<'EOF'
import duckdb
db = duckdb.connect("databases/puritas.duckdb", read_only=True)
db.install_extension("fts")
db.load_extension("fts")
print(db.sql("""
    SELECT b.author, b.title, p.ordinal, left(p.text, 80) AS opening
    FROM (SELECT *, fts_main_passages.match_bm25(id, 'smoking flax') AS score FROM passages) p
    JOIN books b ON b.id = p.book_id
    WHERE p.score IS NOT NULL
    ORDER BY p.score DESC
    LIMIT 10
"""))
EOF
```

The [Project Puritas source collection](https://drive.google.com/drive/folders/1A4I48vrLiXQoqRW4q0OAWtktVc3oxfhb) provides the source editions. The subject classifications and summaries are generated research aids.

## Use the library with an AI agent

Give your agent the [research guide](AGENTS.md) and access to the downloaded databases. The guide shows how to go from a research question to a shortlist and verify sources. The [query tool](scripts/query_library.py) returns JSON for subjects, matching works, summaries, and passages.

The diagram follows a real lookup. The agent moves from the ontology to the summaries and then to the source text, and reads about 12,000 tokens to reach a cited answer.

![An agent finds the assurance concept, shortlists 328 works that cite Romans 8, opens Calamy's Evidence for Heaven, and reads section 9's passages, about 12,000 tokens in all](docs/data-model/agent-lookup.svg)

The shortlist step looks like this:

```sh
uv run --script scripts/query_library.py works --concept assurance --scripture-book romans --chapter 8
```

## Build the Astro catalogue

Use Node.js 22.12 or later, npm, and uv. Run from the root of this repository:

```sh
npm ci
npm run data:release
npm run build
npm run preview
```

`data:release` downloads the three pinned release assets, verifies their SHA-256 checksums, and exports the data Astro uses. It needs about 2.05 GB of temporary download space. If you have already downloaded the files, you can reuse them:

```sh
npm run data:local -- --db-dir ./databases
```

`npm run data:local` looks in `databases/` first, then in the checkout’s parent directory. Use `npm run dev` for development and `npm run build && npm run preview` to test the generated Pagefind index. Re-run the export and build to update the catalogue.

Astro renders the catalogue, author pages, and summaries into `dist/`. Work and section search use Pagefind, while Scripture lookup and catalogue filters run in the browser. The site includes source links and recovery notes. Each author page opens with a short biography drawn from that author's works in the library, with links to the works it cites. These come from `data/author-biographies.json`, which is generated and kept in the repository. A few biographies also include outside context that the model supplied, and the page labels it as unverified. For works with an EEBO source, the reading view displays the public Text Creation Partnership transcription and can jump to headings from the section summaries. Full-text search needs the downloaded database; see [Search the full text](#search-the-full-text).

## Deploy to Pages

- **GitHub Pages.** In **Settings → Pages**, choose **GitHub Actions** as the source. Then run **Deploy to GitHub Pages** from the **Actions** tab. The workflow reads the site's URL so links work under the repository path or on a custom domain.
- **GitLab Pages.** Push or mirror the repository to GitLab. The included `.gitlab-ci.yml` builds the default branch and publishes `dist/` using the assigned Pages URL.
- **Other static hosts.** Set `PAGES_URL` to the full public URL, including any base path, when running `npm run build`. Upload `dist/` to the host. Omit the variable when building for a site's root.
