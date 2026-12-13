"""Run the synthetic workflow challenge with live local inference or scoped workers."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import tracemalloc

import jobs


def drive(rid):
    for _ in range(100):
        r = jobs.read(rid)
        if r["status"] not in ("running", "queued"):
            break
        jobs.tick(rid)
    return jobs.read(rid)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["local", "review", "worker", "resume"])
    p.add_argument("--solo", action="store_true")
    p.add_argument("--run")
    args = p.parse_args()
    jobs.migrate()
    source = Path("examples/booking.html").read_text(encoding="utf8")
    tracemalloc.start()
    start = time.monotonic()
    rid = args.run if args.mode == "resume" else jobs.create(
        "booking.html", source, args.mode, solo=args.solo)["id"]
    r = drive(rid)
    print(rid, r["status"], "calls", r["calls"], "wall_seconds", round(time.monotonic()-start, 4),
          "python_peak_bytes", tracemalloc.get_traced_memory()[1])
    if r["status"] == "review":
        assert source == r["html"]
        expected = ["Contact email", "Close dialog", "Explore upcoming workshops", "", "",
                    "Workshop availability calendar"]
        actual = [f["proposal"] if f["verified"] else "" for f in r["findings"]]
        assert len(actual) == len(expected)
        print("Matches including holds", sum(a == b for a, b in zip(actual, expected)), "/", len(expected))
        print("False changes", sum(bool(a) and a != b for a,b in zip(actual, expected)))
        print("Proposals", json.dumps(actual))
        for key, task in r["tasks"].items():
            print(task["role"], hashlib.sha256(json.dumps(task["messages"]).encode()).hexdigest()[:12],
                  json.dumps(task["result"]))


if __name__ == "__main__":
    main()
