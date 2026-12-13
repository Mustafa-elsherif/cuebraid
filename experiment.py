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
    p.add_argument("mode", choices=["local", "review", "ranked", "worker", "resume"])
    p.add_argument("--solo", action="store_true")
    p.add_argument("--run")
    p.add_argument("--page", choices=["booking", "library"], default="booking")
    args = p.parse_args()
    jobs.migrate()
    name = args.page + ".html"
    source = (Path("examples")/name).read_text(encoding="utf8")
    if args.mode == "resume" and not args.run:
        p.error("--run required to resume")
    if args.solo and args.mode in ("review", "ranked"):
        p.error("--solo requires inference")
    tracemalloc.start()
    start = time.monotonic()
    rid = args.run if args.mode == "resume" else jobs.create(
        name, source, args.mode, solo=args.solo)["id"]
    r = drive(rid)
    print(rid, r["status"], "calls", r["calls"], "wall_seconds", round(time.monotonic()-start, 4),
          "python_peak_bytes", tracemalloc.get_traced_memory()[1])
    if r["status"] in ("review", "approved"):
        assert source == r["html"].replace("\r\n", "\n")
        expected = ["Contact email", "Close dialog", "Explore upcoming workshops", "", "",
                    "Workshop availability calendar"]
        if args.page == "library":
            expected = ["Library card number", "Renew selected loans", "", "Branch", "", "تسجيل الخروج"]
        actual = [f["proposal"] if f["verified"] else "" for f in r["findings"]]
        assert len(actual) == len(expected)
        print("Matches including holds", sum(a == b for a, b in zip(actual, expected)), "/", len(expected))
        print("False changes", sum(bool(a) and a != b for a,b in zip(actual, expected)))
        print("Proposals", json.dumps(actual))
        citations = [(f, c) for task in r["tasks"].values() for c in task["result"]
                     if c["tool"] != "lookup" for f in r["findings"] if c["id"] == f["id"]]
        print("Retrieved citations", sum(c["cite"] in {h["id"] for h in f["evidence"]}
                                         for f, c in citations), "/", len(citations))
        print("Attempts", r["calls"], "completed tasks", len(r["tasks"]))
        for key, task in r["tasks"].items():
            print(task["role"], hashlib.sha256(json.dumps(task["messages"]).encode()).hexdigest()[:12],
                  json.dumps(task["result"]))


if __name__ == "__main__":
    main()
