"""Collate the additions independently against TCP and check old and new segment coverage."""

import argparse
import json
import re
import zipfile
from pathlib import Path

from index_trial import load_trial
from recover import PARENTS
from structure import MEMBER, before_recovery, check, digest, parse


def direct_text(div):
    # Compare visible text only. Translate the TCP gap descriptions and supply
    # the note labels in the same format as the reader sees in this edition.
    children = [c for c in div if not c.tag.endswith("}div")]
    for child in children:
        for gap in child.findall(".//{*}gap"):
            value = gap.attrib["extent"]
            gap.clear(keep_tail=True)
            gap.text = f"〈{value}〉"
        for note in child.findall(".//{*}note"):
            note.text = " [" + (note.get("n") + " " if note.get("n") else "") + (note.text or "")
            note.tail = "] " + (note.tail or "")
    return [" ".join("".join(c.itertext()).split()) for c in children if not c.tag.endswith("}pb")]


def tokens(s):
    return re.findall("[a-z]+", s.lower().replace("ſ", "s").replace("v", "u").replace("j", "i"))


def collate(out, tcp, row):
    bid, code = row["book_id"], row["tcp_id"]
    _, parts, _, gaps = json.loads((out / "rows" / (bid + ".json")).read_bytes())
    data = (tcp / (code + ".xml")).read_bytes()
    check(digest(data) == row["tcp_sha256"], code)
    doc = parse(data)
    missing = [
        e.attrib["extent"]
        for e in doc.findall('.//{*}gap[@reason="missing"]')
        if "page" in e.get("extent", "")
    ]
    pages = [g[3].strip("〈〉").removesuffix(" missing") for g in gaps if g[2] == "missing_page"]
    check(pages == missing, f"{code} page gaps {pages} vs {missing}")
    for g in gaps:
        if g[2] == "missing_block":
            check(
                doc.find('.//{*}gap[@reason="illegible"][@extent="' + g[3].strip("〈〉") + '"]') is not None,
                "Missing TCP block marker",
            )
    result = {"marked_gaps": [g[3] for g in gaps], "minimum_missing_pages": sum(g[4] for g in gaps)}
    if code not in PARENTS:
        return result
    with zipfile.ZipFile(out / "Project Puritas" / row["filename"]) as z:
        fixed = z.read(MEMBER)
    audit = json.loads((out / "audit" / (bid + ".json")).read_bytes())
    previous = before_recovery(fixed, audit)
    check(digest(previous) == audit["clean_sha256"], "Pre-recovery digest")
    div = doc.findall(".//{*}div")[PARENTS[code][0] - 1]
    expected = direct_text(div)
    added = parse(fixed).findall('.//{*}section[@data-tcp="' + code + '"]')
    actual = [
        " ".join("".join(c.itertext()).split()) for s in added for c in s if c.tag.endswith(("}h2", "}p"))
    ]
    check(expected == actual, f"{code} text mismatch")
    matches = [int(x) for s in added for x in s.xpath(".//@data-page") if x]
    if code == "A22507":
        check(matches == list(range(1, 15)), "Intro pages")
        check(
            len([n for s in added for n in s.findall('.//{*}span[@class="tcp-note"]')]) == 102,
            "Missing marginal note",
        )
    # Verify the rendered text is indexed too, allowing block splits. Require
    # long passages to be absent in the prior edition even under spelling folds.
    if expected:
        old = " " + " ".join(tokens(" ".join(parse(previous).itertext()))) + " "
        new = " ".join(" ".join(p[7].split()) for p in parts)
        for i, para in enumerate(expected):
            if code == "A22507" and i == 0:
                check(para in [p[4] for p in parts], "Missing preface title")
            else:
                check(para in new, f"{code} block {i} absent from passages")
            seq = tokens(para)
            if len(seq) >= 15:
                check(" " + " ".join(seq) + " " not in old, f"{code} duplicated block {i}")
    result.update(
        recovered_blocks=len(expected), printed_pages=matches, added_catalogue_words=row["recovered_words"]
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "out", "tcp"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    rows = load_trial(a.root.resolve(), a.out.resolve())
    result = {}
    for row in rows.values():
        item = collate(a.out, a.tcp, row)
        print(row["tcp_id"], item, flush=True)
        result[row["tcp_id"]] = item
    (a.out / "recovery.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
