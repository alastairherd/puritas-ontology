"""Run the library's v4 pipeline on verified staged rows, with a private pass cache."""

import argparse
import json
import sys
import time
from concurrent import futures
from pathlib import Path

import duckdb
from index_trial import load_trial
from structure import check, digest


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    tmp.replace(path)


def run(root, out, phase, workers):
    sys.path[:0] = [str(root), str(root / ".pipeline_snapshot")]
    import run_v4 as r

    base = out.parent / "validated" if phase == "intact" else out
    changed = load_trial(root, base)
    work = out / "ember"
    work.mkdir(exist_ok=True)
    r.RUN, r.CACHE, r.STOP = map(str, [work, work / "cache", work / "STOP"])
    check(r.MODEL == "muse-ember-1.1", "Expected Muse Ember 1.1")
    with duckdb.connect(str(root / "puritas-summaries.duckdb"), read_only=True) as db:
        versions = dict(db.execute("select book_id,prompt_version from books").fetchall())
    with duckdb.connect(str(root / "puritas.duckdb"), read_only=True) as db:
        check(
            not set(changed).intersection(
                x[0] for x in db.execute("select distinct book_id from gap_supplements").fetchall()
            ),
            "Review supplements before running",
        )

    def load(bid, supplements):
        data = (base / "rows" / (bid + ".json")).read_bytes()
        check(digest(data) == changed[bid]["rows_sha256"], "Unexpected source")
        book, parts, _, _ = json.loads(data)
        return tuple(book[:5] + [len(parts)]), [(p[2], p[4], p[7]) for p in parts]

    r.cs.load_book = load
    client = r.Client()

    def process(bid):
        row = changed[bid]
        dest = work / (row["tcp_id"] + ".json")
        if dest.exists():
            check(json.loads(dest.read_text())["rows_sha256"] == row["rows_sha256"], "Stale summary")
            return
        start = time.monotonic()
        r.log(f"Starting {row['tcp_id']}")
        check(versions[bid] in (r.v4.PROMPT_VERSION, r.v4.COMMENTARY_VERSION), "Unexpected prompt")
        result = r.summarise(client, bid, [], commentary=versions[bid] == r.v4.COMMENTARY_VERSION)
        check(all(s["summary"] for s in result["sections"]), "Missing section")
        result.update(seconds=time.monotonic() - start, rows_sha256=row["rows_sha256"], model=r.MODEL_TAG)
        save(dest, result)
        r.log(f"Completed {row['tcp_id']}, anchors {result['anchors']}")

    ids = [
        bid
        for bid, row in changed.items()
        if phase == "all"
        or (row["tcp_id"] in {"A22507", "A55363", "A57385", "A88989"}) == (phase == "repairs")
    ]
    ids.sort(key=lambda b: changed[b]["words"], reverse=True)
    if phase == "intact":
        process(ids.pop())  # verify the connection with the shortest work
    failures = []
    with futures.ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(process, bid): bid for bid in ids}
        for job in futures.as_completed(jobs):
            try:
                job.result()
            except r.RateLimited:
                Path(r.STOP).touch()
                raise
            except (ValueError, RuntimeError, KeyError, OSError, TypeError) as e:
                failures.append(jobs[job])
                r.log(f"Failed {jobs[job]}: {e}")
    r.log(str(client.stats))
    check(not failures, str(failures))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("phase", choices=["intact", "repairs", "all"])
    p.add_argument("--workers", type=int, default=12)
    args = p.parse_args()
    run(args.root.resolve(), args.out.resolve(), args.phase, args.workers)
