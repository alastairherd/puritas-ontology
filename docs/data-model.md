# How the library data fits together

A data model is a plan for what to store and how to connect it. In Puritan Library the main thing we keep track of is a **work**, such as a book, sermon, or tract. Each work in the catalogue has a unique work ID. The databases use the same ID wherever they record something about that work.

## What the three databases store

```mermaid
flowchart TB
    work["One work in the catalogue<br/>A Cluster of Sweetest Grapes"]
    id["The same work ID links its records"]
    work --- id
    id --- text["Text database<br/>Catalogue entry and numbered passages"]
    id --- summary["Summaries database<br/>Work overview, section summaries, Scripture references"]
    id --- ontology["Subject ontology database<br/>Main subject, other subjects, kind of work"]
```

Think of a table as a sheet where each row records one thing. The catalogue has one row for the work. The passages table has many rows for that work, one per passage. The summaries database records where a section starts and ends by storing the first and last passage numbers. The site and query tools can use those numbers to find the relevant text.

The subject ontology is the library's organised list of topics. **Christ and salvation** is a broad branch and **assurance** is one topic within it. Several works can share a topic, and one work can cover several topics. For example, *Crumbs of Comfort* is primarily about assurance, with faith and repentance and sanctification as secondary subjects. The database stores each work-and-topic pairing separately, so you can search by the main topic or include secondary topics too.

In the databases, the work ID is called `books.id` in the text database and `book_id` in the related tables. Matching rows on that ID is called a **join**.

## How a reader gets from a question to the text

```mermaid
flowchart TB
    question["Which works discuss assurance<br/>and refer to Romans 8?"]
    question --> topic["Subject ontology<br/>Find works tagged Assurance"]
    question --> scripture["Summaries database<br/>Find works linked to Romans 8"]
    topic --> shortlist["Keep works that appear on both lists"]
    scripture --> shortlist
    shortlist --> sections["Read the overview and choose a section"]
    sections --> original["Open its numbered passages<br/>and check the source edition"]
```

*A Cluster of Sweetest Grapes* by Christopher Jelinger is one match in the released databases. The topic and Bible reference help you find it. The section summaries help you decide where to read, and the text and source edition let you check what Jelinger actually says. A work can refer to a Bible passage briefly, so a match is a starting point for reading.

The catalogue links to the Project Puritas edition and to Early English Books Online when an EEBO link is available. If part of a source edition is missing, recovered material has a separate record with its own source, leaving the original passage numbers usable.

For table names and a runnable example, see the [research guide](../AGENTS.md).
