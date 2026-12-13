"""Restore only direct TCP material omitted by the four failed parent exports."""

import argparse
import csv
import json
import shutil
import sys
import zipfile
from html import escape
from pathlib import Path

import duckdb
from index_trial import load_trial
from lxml import etree
from structure import MEMBER, PAGE, check, digest, parse, restore
from trial import map_passages

ERROR = b"<h1>\n   504 Gateway Time-out\n  </h1>\n  The server didnit respond in time.\n  "
# One-based TCP division, expected number of child divisions
PARENTS = {"A22507": (4, 35), "A55363": (4, 23), "A57385": (44, 6), "A88989": (6, 11)}


def tag(e):
    return etree.QName(e).localname


def render(e):
    """Retain the TCP spelling and recorded lacunae. Join line-break hyphenations."""
    name = tag(e)
    if name == "gap":
        check(e.get("reason") == "illegible", "Unexpected gap")
        return "〈" + escape(e.attrib["extent"]) + "〉"
    if name == "pb":
        return '<span data-facs="{}" data-page="{}"></span>'.format(
            escape(e.get("facs", "")), escape(e.get("n", ""))
        )
    if name == "g":
        check(
            e.get("ref") in {"char:EOLhyphen", "char:EOLunhyphen", "char:punc", "char:cmbAbbrStroke"},
            "Unknown glyph",
        )
        return escape(e.text or "")
    text = escape(e.text or "") + "".join(render(c) + escape(c.tail or "") for c in e)
    if name == "note":
        label = escape(e.get("n", ""))
        return ' <span class="tcp-note">[' + (label + " " if label else "") + text + "]</span> "
    if name == "hi":
        return "<i>" + text + "</i>"
    check(name in {"label", "seg", "head", "p", "trailer"}, name)
    return text


def fragments(xml, code):
    n, children = PARENTS[code]
    node = parse(xml).findall(".//{*}div")[n - 1]
    check(
        not (node.text or "").strip() and all(not (c.tail or "").strip() for c in node),
        "Unwrapped parent text",
    )
    count = len(node.findall("{*}div"))
    check(count == children, "Unexpected child count")
    tags = [tag(c) for c in node]
    intro = [] if code == "A88989" else ["pb", "head"]
    after = []
    if code == "A22507":
        intro += ["p"] * 42
        after = ["trailer"]
    check(tags == intro + ["div"] * count + after, "Unexpected parent material")
    start = []
    for c in node[: len(intro)]:
        body = " ".join(render(c).split())
        if tag(c) == "pb":
            start.append(body)
        elif tag(c) == "head" and code == "A22507":
            start.append("<h2>" + body + "</h2>")
        elif tag(c) == "head":
            start.append('<p role="heading" aria-level="2">' + body + "</p>")
        else:
            start.append("<p>" + body + "</p>")

    def wrap(lines):
        if not lines:
            return b""
        return (
            '<section data-tcp="'
            + code
            + '" data-division="'
            + str(n)
            + '">\n'
            + "\n".join(lines)
            + "\n</section>\n"
        ).encode()

    return wrap(start), wrap(["<p>" + render(node[-1]) + "</p>"] if after else [])


def repair(raw, xml, code):
    check(raw.count(ERROR) == 1, "Unexpected gateway response")
    first, last = fragments(xml, code)
    changes = []

    def apply(data, start, prior, new):
        changes.append(
            {"start": start, "end": start + len(new), "prior": prior.decode(), "sha256": digest(new)}
        )
        return data[:start] + new + data[start + len(prior) :]

    pos = raw.index(ERROR)
    fixed = apply(raw, pos, ERROR, first)
    if last:
        # The first container after the 35 chapters is the errata.
        end = fixed.index(b"Gentle Reader, let me entreat thee to amend these faults")
        pos2 = fixed.rindex(PAGE, pos, end)
        check(fixed[pos:pos2].count(PAGE) == PARENTS[code][1], "Wrong position for FINIS")
        fixed = apply(fixed, pos2, b"", last)
    parse(fixed)
    return fixed, changes


def run(root, base, out, tcp):
    sys.path.insert(0, str(root))
    import puritas_index as pi

    changed = load_trial(root, base)
    check(
        {r["tcp_id"] for r in changed.values() if r["gateway_errors"]} == set(PARENTS),
        "Unexpected editions with gateway errors",
    )
    for folder in ("rows", "audit", "Project Puritas"):
        (out / folder).mkdir(parents=True)
    report = json.loads((base / "report.json").read_bytes())
    with duckdb.connect(str(root / "puritas.duckdb"), read_only=True) as db:
        for r in report["changed"]:
            code, name, bid = r["tcp_id"], r["filename"], r["book_id"]
            paths = [
                Path("Project Puritas") / name,
                Path("rows") / (bid + ".json"),
                Path("audit") / (bid + ".json"),
                Path("audit") / (bid + ".csv"),
            ]
            if code not in PARENTS:
                for path in paths:
                    shutil.copyfile(base / path, out / path)
                continue
            dest, rows, manifest, mapping = [out / path for path in paths]
            audit = json.loads((base / paths[2]).read_bytes())
            xml = (tcp / (code + ".xml")).read_bytes()
            check(digest(xml) == r["tcp_sha256"], "Wrong TCP revision")
            with zipfile.ZipFile(base / paths[0]) as src, zipfile.ZipFile(dest, "x") as z:
                fixed, audit["recoveries"] = repair(src.read(MEMBER), xml, code)
                for e in src.infolist():
                    z.writestr(e, fixed if e.filename == MEMBER else src.read(e))
            with zipfile.ZipFile(root / paths[0]) as orig:
                raw = orig.read(MEMBER)
                check(restore(fixed, audit) == raw, "Reconstruction failed")
            book, prior, _, old_gaps = json.loads((base / paths[1]).read_bytes())
            try:
                pi.ROOT = out
                meta, parts = pi.extract((bid, name, None, dest.stat().st_size))
                comp, gaps = pi._scan_one_epub((bid, name, book[2], book[3]))
            finally:
                pi.ROOT = root
            check(
                list(meta[:6]) == book[:6] and [list(g) for g in gaps] == old_gaps, "Gap or metadata change"
            )
            old = db.execute("select * from passages where book_id=? order by ordinal", [bid]).fetchall()
            remap = map_passages(raw, audit, old, parts, recovered=fixed)
            with mapping.open("x") as f, (base / paths[3]).open() as original:
                writer = csv.writer(f)
                writer.writerow(next(csv.reader(original)))
                writer.writerows(remap)
            manifest.write_text(json.dumps(audit))
            rows.write_text(json.dumps([meta, parts, comp, gaps], ensure_ascii=False))
            words = sum(row[7].count(" ") + 1 for row in parts)
            r.update(
                recovered_words=words - r["words"],
                words=words,
                passages=len(parts),
                gateway_errors=fixed.count(b"504 Gateway"),
                rows_sha256=digest(rows.read_bytes()),
                staged_epub_sha256=digest(dest.read_bytes()),
            )
            check(not r["gateway_errors"], "Gateway response remains")
            print(code, r["recovered_words"], len(parts) - len(prior), flush=True)
    (out / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "base", "out", "tcp"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    run(a.root.resolve(), a.base.resolve(), a.out.resolve(), a.tcp.resolve())
