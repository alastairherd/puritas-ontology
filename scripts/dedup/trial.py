# /// script
# requires-python = ">=3.12"
# dependencies = ["duckdb==2.0.1", "lxml==6.2.0"]
# ///
"""Run a private, read-only source audit and stage corrected EPUBs in a new folder."""

import argparse
import csv
import json
import multiprocessing
import re
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path

import duckdb
from lxml import etree, html
from structure import MEMBER, check, clean_document, digest, parse, restore


def spans(raw):
    """Measure section boundaries using the library's paragraph segmentation rules."""
    doc = html.document_fromstring(raw, parser=html.HTMLParser(encoding="utf-8", no_network=True))
    for e in doc.xpath(
        '//script|//style|//nav|//*[contains(concat(" ",normalize-space(@class)," ")," disclaimer ")]'
    ):
        e.drop_tree()
    block = etree.XPath(
        ".//p|.//li|.//blockquote|.//div|.//section|.//h1|.//h2|.//h3|.//h4|.//h5|.//h6|.//pre|.//td|.//th"
    )
    page = seq = 0
    opened = {}
    positions = {}
    for event, el in etree.iterwalk(doc, events=("start", "end")):
        if event == "end":
            if el in opened:
                key, start = opened.pop(el)
                positions[key] = (start, seq)
            continue
        if el.get("id") == "docpage":
            page += 1
            index = 0
            opened[el] = (page, 0), seq
        elif el.get("class") == "textindentlevelx" and el.tag == "div":
            index += 1
            opened[el] = (page, index), seq
        if el.tag in ("div", "section", "li", "blockquote", "td", "th"):
            if block(el):
                continue
        elif el.tag not in ("pre", "p"):
            continue
        text = " ".join(el.text_content().split())
        if text.startswith("The source for this document is:"):
            continue
        while text:
            cut = len(text) if len(text) <= 1800 else text.rfind(" ", 1000, 1800)
            text = text[cut if cut >= 0 else 1800 :].lstrip()
            seq += 1
    return positions, seq


def map_passages(raw, audit, old, new, recovered=None):
    positions, total = spans(raw)
    original = [p for row in old for p in row[7].split("\n\n")]
    current = [p for row in new for p in row[7].split("\n\n")]
    check(total == len(original), f"Segment mismatch {total} vs {len(original)}")
    targets = [None] * total
    offset = 0
    if recovered is not None:
        restored, count = spans(recovered)
        check(count == len(current), "Recovered length mismatch")
    for i, page in enumerate(audit["kept"], 1):
        a, b = positions[page, 0]
        if recovered is not None:
            offset, end = restored[i, 0]
            check(end - offset == b - a, "Retained page changed")
        targets[a:b] = range(offset, offset + b - a)
        offset += b - a
    check(offset == len(current), "New segment count mismatch")
    for ref in audit["copies"]:
        a, b = positions[ref["page"], 0]
        x, y = positions[ref["parent"], ref["division"]]
        check(b - a == y - x, "Nested segment count changed")
        targets[a:b] = targets[x:y]
    check(
        all(j is not None and p == current[j] for p, j in zip(original, targets)),
        "A source segment has no exact destination",
    )
    owners = [row[2] for row in new for _ in range(row[5], row[6] + 1)]
    mappings = []
    for row in old:
        # An old passage may straddle a boundary or have been re-paragraphed.
        for seg in range(row[5] - 1, row[6]):
            target = targets[seg]
            if (
                mappings
                and mappings[-1][0] == row[2]
                and mappings[-1][1] == owners[target]
                and mappings[-1][5] == target
            ):
                mappings[-1][3] = seg + 1
                mappings[-1][5] = target + 1
            else:
                mappings.append([row[2], owners[target], seg + 1, seg + 1, target + 1, target + 1])
    return mappings


def tcp_check(path, code, clean):
    """Compare independent TEI structure and unique word sequences, tolerating spelling changes."""
    xml = path.read_bytes()
    source = parse(xml)
    check(source.findtext('.//{*}idno[@type="DLPS"]') == code, "Wrong source edition")
    body = source.find("{*}text")
    roots = [
        d for d in body.iter("{*}div") if not any(parent.tag.endswith("}div") for parent in d.iterancestors())
    ]
    for e in body.findall(".//{*}note"):
        e.clear(keep_tail=True)

    def words(node):
        return re.findall(
            "[a-z]+", " ".join(node.itertext()).lower().replace("ſ", "s").replace("v", "u").replace("j", "i")
        )

    # Draw one five-word probe every 25 words from TCP. Only use probes unique
    # in the EPUB for order tests. Repetition can be legitimate in either source.
    probes = {}
    n = 0
    for div in roots:
        tokens = words(div)
        for i in range(0, len(tokens) - 4, 25):
            key = " ".join(tokens[i : i + 5])
            probes[key] = n + i if key not in probes else None
        n += len(tokens)
    seen = {}
    for b in parse(clean).findall('.//*[@id="docpage"]'):
        tokens = words(b)
        for i in range(len(tokens) - 4):
            key = " ".join(tokens[i : i + 5])
            if probes.get(key) is not None:
                seen[key] = probes[key] if key not in seen else None
    from bisect import bisect_left

    order = []
    hits = 0
    for pos in seen.values():
        if pos is None:
            continue
        hits += 1
        i = bisect_left(order, pos)
        if i == len(order):
            order.append(pos)
        else:
            order[i] = pos
    bins = {p // 2000 for p in seen.values() if p is not None}
    return {
        "tcp_id": code,
        "tcp_sha256": digest(xml),
        "tcp_roots": len(roots),
        "tcp_matches": hits,
        "ordered_matches": len(order),
        "unmatched_windows": sorted(set(range(n // 2000)) - bins),
    }


# These adjacent exports are visually identical. TCP records the first as
# a parent with exactly one child and no other content. Pin this exception
# to the reviewed XHTML, never infer it from adjacency alone.
PAIRS = {
    "A88989": (
        "2623ace7a365f14655c73cb72c5265725b45d060ae4fe3a01162c42b7c770e6d",
        {220: 221, 265: 266, 416: 417, 525: 526},
    ),
    "A48431": (
        "09379a915c5da7c3d9a8f7727dd854126dcb33ed3fa569ff2f2498a2a8ef231e",
        {384: 386, 409: 411, 428: 430, 435: 437},
    ),
}


def reviewed_pairs(raw, code, path):
    if code not in PAIRS:
        return {}
    checksum, pairs = PAIRS[code]
    check(digest(raw) == checksum, "Reviewed source has changed")
    divisions = parse(path.read_bytes()).findall(".//{*}div")
    for index in pairs.values():
        d = divisions[index - 1]
        check(
            len(d) == 1
            and d[0].tag == d.tag
            and not (d.text or "").strip()
            and not (d[0].tail or "").strip(),
            "TCP does not support this pair",
        )
    return pairs


def stage(pi, db, out, row, tcp):
    bid, name, author, title, _genre, url, size, count = row
    src = pi.ROOT / "Project Puritas" / name
    dest = out / "Project Puritas" / name
    check(src.stat().st_size == size, "Source size differs")
    with zipfile.ZipFile(src) as z:
        raw = z.read(MEMBER)
        code = url.split("/")[-1].split(".")[0]
        reviewed = reviewed_pairs(raw, code, tcp / (code + ".xml"))
        clean, audit = clean_document(raw, reviewed)
        audit["reviewed_tcp_pairs"] = reviewed
        check(audit["copies"], "No unambiguous nested matches")
        check(clean_document(clean)[0] == clean, "Not idempotent")
        with zipfile.ZipFile(dest, "x") as output:
            for entry in z.infolist():
                output.writestr(entry, clean if entry.filename == MEMBER else z.read(entry))
    with zipfile.ZipFile(dest) as output, zipfile.ZipFile(src) as z:
        check(output.namelist() == z.namelist(), "Archive member mismatch")
        for member in z.namelist():
            data = output.read(member)
            if member == MEMBER:
                data = restore(data, audit)
            check(data == z.read(member), "Failed archive round trip")
    evidence = tcp_check(tcp / (code + ".xml"), code, clean)
    check(
        evidence["tcp_matches"] >= 100 and evidence["ordered_matches"] >= evidence["tcp_matches"] * 0.97,
        f"Source order needs review: {evidence}",
    )
    old = db.execute("select * from passages where book_id=? order by ordinal", [bid]).fetchall()
    check(len(old) == count, "Source passage count differs")
    check(
        not db.execute("select 1 from gap_supplements where book_id=?", [bid]).fetchone(),
        "Remap gap supplements before processing",
    )
    base = pi.ROOT
    try:
        pi.ROOT = out
        book, new = pi.extract((bid, name, None, dest.stat().st_size))
        check(tuple(book[:6]) == tuple(row[:6]), "Metadata differs")
        comp, gaps = pi._scan_one_epub((bid, name, author, title))
    finally:
        pi.ROOT = base
    mapping = map_passages(raw, audit, old, new)
    with (out / "audit" / (bid + ".csv")).open("x") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "old_ordinal",
                "new_ordinal",
                "old_first_segment",
                "old_last_segment",
                "new_first_segment",
                "new_last_segment",
            ]
        )
        writer.writerows(mapping)
    with (out / "audit" / (bid + ".json")).open("x") as handle:
        json.dump(audit, handle)
    with (out / "rows" / (bid + ".json")).open("x") as handle:
        json.dump([book, new, comp, gaps], handle, ensure_ascii=False)

    def words(rows):
        return sum(r[7].count(" ") + 1 for r in rows)

    joins = []
    for first, second in zip(audit["kept"], audit["kept"][1:]):
        if second > first + 1:
            joins.append([first, second])
    return dict(
        book_id=bid,
        filename=name,
        rows_sha256=digest((out / "rows" / (bid + ".json")).read_bytes()),
        source_epub_sha256=digest(src.read_bytes()),
        staged_epub_sha256=digest(dest.read_bytes()),
        original_passages=count,
        passages=len(new),
        old_words=words(old),
        words=words(new),
        verified_segments=old[-1][6],
        copies=len(audit["copies"]),
        retained=len(audit["kept"]),
        joins=joins,
        gateway_errors=clean.count(b"504 Gateway"),
        **evidence,
    )


def process(root, out, row, tcp):
    sys.path.insert(0, str(root))
    import puritas_index as pi

    check(pi.ROOT == root, "Wrong local extractor")
    with closing(duckdb.connect(str(root / "puritas.duckdb"), read_only=True, config={"threads": 1})) as db:
        print("Checking", row[1], flush=True)
        result = stage(pi, db, out, row, tcp)
        (out / "audit" / (row[0] + ".report")).write_text(json.dumps(result))
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--tcp", type=Path, required=True)
    p.add_argument("--only", nargs="+", help="Pilot TCP identifiers")
    a = p.parse_args()
    root = a.root.resolve()
    sys.path.insert(0, str(root))
    import puritas_index as pi

    check(pi.ROOT == root, "Wrong local extractor")
    a.out.mkdir(parents=True, exist_ok=False)
    for d in ["Project Puritas", "rows", "audit"]:
        (a.out / d).mkdir()
    results = []
    scanned = 0
    jobs = []
    with (
        ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("spawn")) as pool,
        closing(duckdb.connect(str(root / "puritas.duckdb"), read_only=True)) as db,
    ):
        books = db.execute("select * from books order by filename").fetchall()
        for row in books:
            if a.only and (row[5] or "").split("/")[-1].split(".")[0] not in a.only:
                continue
            scanned += 1
            with zipfile.ZipFile(root / "Project Puritas" / row[1]) as z:
                if z.read(MEMBER).count(b'id="docpage"') == 1:
                    continue
            jobs.append(pool.submit(process, root, a.out, row, a.tcp))
        for job in jobs:
            result = job.result()
            print(json.dumps(result), flush=True)
            results.append(result)
    if a.only:
        check(sorted(a.only) == sorted(r["tcp_id"] for r in results), "Incomplete pilot")
    report = {"scanned": scanned, "full": not a.only, "changed": results}
    (a.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Verified", len(results), "of", scanned, "scanned")


if __name__ == "__main__":
    main()
