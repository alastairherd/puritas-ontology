"""Reread suspect sections individually, with no neighboring text in the prompt."""

import argparse
import json
import math
import sys
import time
from concurrent import futures
from pathlib import Path

import duckdb
from index_trial import load_trial
from refresh import save
from structure import check, digest


def plan(r, out, row):
    bid = row["book_id"]
    data = (out / "rows" / (bid + ".json")).read_bytes()
    check(digest(data) == row["rows_sha256"], "Stale text")
    book, parts, _, _ = json.loads(data)
    rows = [(p[2], p[4], p[7]) for p in parts]
    words = sum(len(t.split()) for _, _, t in rows)
    groups = r.cs.plan_sections(
        rows,
        max_sections=max(r.v4.MAX_SECTIONS, math.ceil(words / 6000)),
        max_section_words=r.v4.MAX_SECTION_WORDS,
    )
    return tuple(book[:5] + [len(parts)]), groups


def locate(ra, anchor, g):
    return ra.score_section(anchor, False, [(i, ra.norm(text)) for i, text in enumerate(g["texts"])])[0]


def run(root, out, workers, wait):
    sys.path[:0] = [str(root), str(root / ".pipeline_snapshot")]
    import rescore_anchors as ra
    import run_v4 as r

    changed = load_trial(root, out)
    folder = out / "rereads"
    folder.mkdir(exist_ok=True)
    r.RUN = str(folder)
    r.CACHE = str(folder / "cache")
    r.STOP = str(out / "ember/STOP")
    r.RPM_BUDGET = 50
    r.TPM_BUDGET = 1850000
    client = r.Client()
    with duckdb.connect(str(root / "puritas-summaries.duckdb"), read_only=True) as db:
        versions = dict(db.execute("select book_id,prompt_version from books").fetchall())

    def read(meta, groups, n, commentary, path, reason):
        if Path(r.STOP).exists():
            raise InterruptedError("Stopped")
        g = groups[n - 1]
        use = {"in": 0, "out": 0, "reasoning": 0, "calls": 0, "cached_calls": 0}
        msg = r.v4.build_prompt(meta, groups, n - 1, n, False, commentary)
        msg[1][
            "content"
        ] += """\n\nFor this isolated quality check return only the sections array inside a JSON object.
Omit the pass_note and all other outer fields. Copy the anchor from one passage verbatim,
including original spelling. Never quote a reconstructed reading. Keep the summary within the stated maximum."""
        for attempt in range(2):
            obj = r.cached_json(client, meta[0], msg, use, max_output=12000, expect=1)
            s = obj["sections"][0]
            if locate(ra, s.get("anchor"), g) in ("exact", "short"):
                break
            msg[1]["content"] += (
                "\nSelect a different anchor, copying 9 consecutive words exactly from the body."
            )
        save(
            path,
            {
                "n": n,
                "section": s,
                "usage": use,
                "reason": reason,
                "match": locate(ra, s.get("anchor"), g),
                "text_sha256": digest("\n".join(g["texts"]).encode()),
            },
        )

    seen = set()
    submitted = set()
    ready = set()
    jobs = {}
    plans = {}
    deadline = time.monotonic() + wait * 60
    with futures.ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            for bid, row in changed.items():
                code = row["tcp_id"]
                if code in ready:
                    continue
                final = out / "ember" / (code + ".json")
                files = [final] if final.exists() else list((out / "ember/cache" / bid).glob("*.json"))
                for path in files:
                    if path in seen:
                        continue
                    seen.add(path)
                    if bid not in plans:
                        plans[bid] = plan(r, out, row)
                    meta, groups = plans[bid]
                    for s in json.loads(path.read_bytes()).get("sections", []):
                        if not isinstance(s, dict) or not str(s.get("n")).isdigit():
                            continue
                        n = int(s["n"])
                        if not 1 <= n <= len(groups):
                            continue
                        dest = folder / f"{code}-{n}.json"
                        if dest in submitted or dest.exists():
                            continue
                        group = groups[n - 1]
                        match = locate(ra, s.get("anchor"), group)
                        over = len((s.get("summary") or "").split()) > r.v4.cap_words(group["words"]) * 1.15
                        if match in ("exact", "short") and not over:
                            continue
                        submitted.add(dest)
                        jobs[
                            pool.submit(
                                read,
                                meta,
                                groups,
                                n,
                                versions[bid] == r.v4.COMMENTARY_VERSION,
                                dest,
                                "length" if over else match,
                            )
                        ] = dest
                    if path == final:
                        ready.add(code)
            for job in list(jobs):
                if job.done():
                    dest = jobs.pop(job)
                    try:
                        job.result()
                    except r.RateLimited:
                        Path(r.STOP).touch()
                        raise
                    except (ValueError, RuntimeError, KeyError, IndexError, TypeError) as exc:
                        r.log(f"Failed {dest.name}: {exc}")
            r.log(f"Full books {len(ready)}/{len(changed)}, outstanding {len(jobs)}, {client.stats}")
            if len(ready) == len(changed) and not jobs:
                break
            if (time.monotonic() >= deadline and not jobs) or Path(r.STOP).exists():
                break
            time.sleep(20)
    check(all(path.exists() for path in submitted), "Reread failed, check run.log")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--workers", type=int, default=24)
    p.add_argument("--wait", type=int, default=0)
    args = p.parse_args()
    run(args.root.resolve(), args.out.resolve(), args.workers, args.wait)
