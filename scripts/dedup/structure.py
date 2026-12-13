"""Reversible removal of Project Puritas standalone exports of nested divisions."""

import re
import zlib
from base64 import b64decode, b64encode
from collections import defaultdict
from hashlib import sha256

from lxml import etree

PAGE = b'<div class="maincontent">\n<div id="docpage">\n'
HEAD = PAGE + b'<div id="doccontent">\n<div>\n'
END = b'<a id="bottom" name="bottom">\n</a>\n</div>\n<br/>\n<br/>\n<br/>\n'
TAIL = b"\n</div>\n</div>\n</div>\n" + END
INNER = b'<div class="textindentlevelx">'
DIV = re.compile(rb"<div(?: [^>]*)?>|</div>")
INDENT = re.compile(rb"(?m)^ +")
MEMBER = "EPUB/text.xhtml"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def parse(data):
    return etree.fromstring(data, etree.XMLParser(resolve_entities=False, no_network=True, collect_ids=False))


def pages(raw):
    """Do not consume anything between wrappers, even an error from the source site."""
    starts = [m.start() for m in re.finditer(re.escape(PAGE), raw)]
    ends = [m.end() for m in re.finditer(re.escape(END), raw)]
    doc = parse(raw)
    body = doc.find("{*}body")
    roots = body.findall('./{*}div[@class="maincontent"]')
    check(
        len(roots) == len(starts) == len(ends) == len(doc.findall('.//*[@id="docpage"]')),
        "Unrecognised document wrappers",
    )
    for i, (start, end) in enumerate(zip(starts, ends)):
        check(start < end and (i == 0 or ends[i - 1] <= start), "Overlapping pages")
        yield i + 1, start, end


def divisions(page):
    """Locate whole divisions by byte offset, numbered in opening-tag order."""
    stack = []
    index = 0
    for m in DIV.finditer(page):
        tag = m.group()
        if tag == b"</div>":
            start, number = stack.pop()
            if number:
                yield number, start, m.end()
        elif not tag.endswith(b"/>"):
            nested = tag == INNER
            index += nested
            stack.append((m.start(), index if nested else None))
    check(not stack, "Unbalanced div elements")


def before_recovery(data, audit):
    for edit in reversed(audit.get("recoveries", [])):
        a, b = edit["start"], edit["end"]
        check(digest(data[a:b]) == edit["sha256"], "Unexpected recovery content")
        data = data[:a] + edit["prior"].encode() + data[b:]
    return data


def restore(clean, audit):
    """Recreate the input XHTML using only cleaned bytes and the recorded references."""
    clean = before_recovery(clean, audit)
    check(digest(clean) == audit["clean_sha256"], "Unexpected cleaned document")
    result = bytearray()
    cursor = 0
    for ref in audit["copies"]:
        pos = ref["insert_at"]
        result.extend(clean[cursor:pos])
        cursor = pos
        src = clean[ref["start"] : ref["end"]]
        widths = iter(zlib.decompress(b64decode(ref["indent"])))
        content = INDENT.sub(lambda _, widths=widths: b" " * next(widths), src)
        check(digest(content) == ref["sha256"], "Reconstruction mismatch")
        result.extend(HEAD + content + TAIL)
    result.extend(clean[cursor:])
    check(digest(result) == audit["source_sha256"], "Source checksum mismatch")
    return bytes(result)


def clean_document(raw, reviewed=()):
    """reviewed lists the first page of independently confirmed adjacent pairs."""
    locations = defaultdict(list)
    candidates = {}
    bounds = list(pages(raw))
    check(b"<![CDATA[" not in raw and b"<!--" not in raw, "Unsupported markup")
    for number, start, end in bounds:
        page = raw[start:end]
        inner = list(divisions(page))
        wrapped = (
            page.startswith(HEAD + INNER)
            and page.endswith(TAIL)
            and (1, len(HEAD), len(page) - len(TAIL)) in inner
        )
        for index, a, b in inner:
            sub = page[a:b]
            if b"<pre" in sub or b"xml:space" in sub or b"\t" in sub:
                continue
            key = digest(INDENT.sub(b"", sub))
            if wrapped and index == 1 and number not in reviewed:
                candidates[number] = key
            else:
                locations[key].append((number, index, start + a, start + b))

    for page in reviewed:
        check(0 < page < len(bounds), "Invalid source reference")
        _, a, b = bounds[page - 1]
        _, x, y = bounds[page]
        check(
            b == x and raw[a:b] == raw[x:y] and page + 1 in candidates, "Reviewed pair is no longer identical"
        )
    # A standalone page cannot serve as evidence for removing its own children
    # if it will itself be discarded. Find actual retained targets in source order.
    clean = bytearray()
    kept = {}
    refs = []
    cursor = 0
    for page, start, end in bounds:
        clean.extend(raw[cursor:start])
        cursor = end
        matches = [m for m in locations.get(candidates.get(page), ()) if m[0] in kept]
        if page - 1 in reviewed:
            check(len(matches) == 1 and matches[0][:2] == (page - 1, 1), "Wrong reviewed target")
        if len(matches) != 1:
            kept[page] = start - len(clean)
            clean.extend(raw[start:end])
            continue
        parent, index, a, b = matches[0]
        sub = raw[start + len(HEAD) : end - len(TAIL)]
        check(INDENT.sub(b"", sub) == INDENT.sub(b"", raw[a:b]), "Content differs")
        widths = bytes(len(m[0]) for m in INDENT.finditer(sub))
        refs.append(
            {
                "page": page,
                "parent": parent,
                "division": index,
                "insert_at": len(clean),
                "start": a - kept[parent],
                "end": b - kept[parent],
                "sha256": digest(sub),
                "indent": b64encode(zlib.compress(widths)).decode(),
            }
        )
    clean.extend(raw[cursor:])
    clean = bytes(clean)
    for ref in refs:
        hits = [m for m in locations[candidates[ref["page"]]] if m[0] in kept]
        check(len(hits) == 1, "Ambiguous match among retained pages")
    check(len(list(pages(clean))) == len(kept), "Wrong number of retained pages")
    audit = {"source_sha256": digest(raw), "clean_sha256": digest(clean), "kept": list(kept), "copies": refs}
    check(restore(clean, audit) == raw, "Round trip failed")
    return clean, audit
