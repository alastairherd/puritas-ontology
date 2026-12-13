"""Integrate isolated rereads and generate the final book entries from the checked sections."""

import argparse
import json
import re
import sys
import time
from concurrent import futures
from pathlib import Path

from index_trial import load_trial
from refresh import save
from reread import locate, plan
from structure import check, digest


def verbatim(anchor, texts):
    """Copy the original punctuation and spelling. Never splice separate passages."""
    if anchor and any(anchor in t for t in texts):
        return anchor

    def words(text):
        return list(re.finditer(r"[a-zA-Z0-9]+", text))

    tokens = [m.group().lower() for m in words(anchor)]
    for cut in range(min(3, len(tokens) - 3)):
        for start in range(cut + 1):
            target = tokens[start : len(tokens) - cut + start]
            for t in texts:
                spans = words(t)
                seq = [m.group().lower() for m in spans]
                for i, token in enumerate(seq):
                    if token == target[0] and seq[i : i + len(target)] == target:
                        return t[spans[i].start() : spans[i + len(target) - 1].end()]
    return None


def integrate(r, ra, result, groups, patches):
    code = result["meta"][0]
    amended = []
    exact = []
    for s, g, path in zip(result["sections"], groups, patches, strict=True):
        n = s["n"]
        check(
            g["n"] == n and g["first"] == s["first_passage"] and g["last"] == s["last_passage"],
            f"{code} group mismatch",
        )
        body = " ".join(g["texts"])
        if path:
            fix = json.loads(path.read_bytes())
            check(
                fix["text_sha256"] == digest("\n".join(g["texts"]).encode()) and fix["n"] == n,
                "Wrong section",
            )
            raw = fix["section"]
            scr = [str(x) for x in raw.get("scripture") or []]
            exp = (
                str(raw.get("expounds") or "").strip() or None
                if result["prompt_version"] == r.v4.COMMENTARY_VERSION
                else None
            )
            s.update(
                summary=raw["summary"].strip(),
                section_type=raw.get("section_type") or "",
                key_points=[str(x) for x in raw.get("key_points") or []][:5],
                scripture=scr,
                scripture_found=[r.v4.scripture_found(x, body) for x in scr],
                people_and_works=[str(x) for x in raw.get("people_and_works") or []][:12],
                anchor=raw.get("anchor") or "",
                expounds=exp,
                expounds_found=r.v4.scripture_found(exp, body) if exp else None,
            )
            for key, value in fix["usage"].items():
                result["usage"][key] += value
            amended.append(n)
        literal = verbatim(s["anchor"], g["texts"])
        if literal is None or locate(ra, literal, g) not in ("exact", "short"):
            # Very short or heavily damaged text can defeat the model and scorer.
            # Use a continuous source excerpt and explicitly identify these cases.
            excerpt = max((part for t in g["texts"] for part in t.split("\n\n")), key=len).split()
            i = max(0, len(excerpt) // 2 - 6)
            literal = " ".join(excerpt[i : i + 12])
            exact.append(n)
        s["anchor"] = literal
        s["anchor_ok"] = bool(r.run_api.anchor_ok(literal, body))
        check(any(literal in text for text in g["texts"]), f"Nonliteral anchor {code} {n}")
    result["isolated_sections"] = amended
    result["excerpt_anchors"] = exact
    result["anchors"] = f"{sum(s['anchor_ok'] for s in result['sections'])}/{len(groups)}"


def run(root, out, wait):
    sys.path[:0] = [str(root), str(root / ".pipeline_snapshot")]
    import rescore_anchors as ra
    import run_v4 as r

    rows = load_trial(root, out)
    folder = out / "refined"
    folder.mkdir(exist_ok=True)
    r.RUN = str(folder)
    r.CACHE = str(folder / "cache")
    client = r.Client()

    def finish(row, result, groups, patches):
        code, bid = row["tcp_id"], row["book_id"]
        integrate(r, ra, result, groups, patches)
        sec = result["sections"]
        if result["isolated_sections"] or not result["checks"]["structure_ok"]:
            # Keep pass notes in source order, regardless of API completion order.
            passes = []
            for a, b, whole in r.v4.plan_passes(groups, "meta"):
                msg = r.v4.build_prompt(
                    result["meta"], groups, a, b, whole, result["prompt_version"] == r.v4.COMMENTARY_VERSION
                )
                key = digest((r.v4.PROMPT_VERSION + r.MODEL_TAG + msg[1]["content"]).encode())[:24]
                passes.append(json.loads((out / "ember/cache" / bid / (key + ".json")).read_bytes()))
            msg = r.v4.build_reduce(result["meta"], groups, sec, passes)
            for attempt in range(3):
                book = r.cached_json(client, bid, msg, result["usage"], 60000, need_book=True)
                checks = r.v4.checks(book, sec, len(groups))
                if (
                    checks["structure_ok"]
                    and not checks["missing_book_fields"]
                    and r.classification_row(bid, book.get("classification"))[-2]
                ):
                    break
                msg[1]["content"] += (
                    f"\nCheck that sections 1 through {len(groups)} are covered exactly once, in order, with valid taxonomy IDs and all required fields."
                )
            else:
                raise ValueError(f"{code} failed checks: {checks}")
            result.update(book=book, checks=checks)
        save(folder / (code + ".json"), result)
        r.log(
            f"{code} reread {len(result['isolated_sections'])}, excerpt anchors {result['excerpt_anchors']}"
        )

    pending = set(rows)
    plans = {}
    jobs = {}
    deadline = time.monotonic() + wait * 60
    with futures.ThreadPoolExecutor(max_workers=5) as pool:
        while pending or jobs:
            for bid in list(pending):
                row = rows[bid]
                code = row["tcp_id"]
                if (folder / (code + ".json")).exists():
                    pending.remove(bid)
                    continue
                path = out / "ember" / (code + ".json")
                if not path.exists():
                    continue
                if code not in plans:
                    result = json.loads(path.read_bytes())
                    _, groups = plan(r, out, row)
                    need = [
                        s["n"]
                        if (
                            locate(ra, s["anchor"], g) not in ("short", "exact")
                            or s["n"] in result["checks"]["over_cap"]
                        )
                        else None
                        for s, g in zip(result["sections"], groups, strict=True)
                    ]
                    plans[code] = result, groups, need
                result, groups, need = plans[code]
                patches = [
                    next(
                        (
                            out / sub / f"{code}-{n}.json"
                            for sub in ("prefetched", "rereads")
                            if (out / sub / f"{code}-{n}.json").exists()
                        ),
                        None,
                    )
                    if n
                    else None
                    for n in need
                ]
                if any(n and not patch for n, patch in zip(need, patches, strict=True)):
                    continue
                jobs[pool.submit(finish, row, result, groups, patches)] = code
                pending.remove(bid)
                del plans[code]
            for job in list(jobs):
                if job.done():
                    del jobs[job]
                    job.result()
            if pending and time.monotonic() > deadline:
                raise ValueError("Incomplete rereads " + str([rows[b]["tcp_id"] for b in pending]))
            if pending or jobs:
                time.sleep(10)
    r.log(str(client.stats))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--wait", type=int, default=0)
    args = p.parse_args()
    run(args.root.resolve(), args.out.resolve(), args.wait)
