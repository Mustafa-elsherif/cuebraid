"""Trusted local transport for inference tasks. Use one operator per data directory."""
import argparse
import json
import sys

import jobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("task", nargs="?")
    args = parser.parse_args()
    jobs.migrate()
    if args.task:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("Oversized.")
        jobs.submit(args.run, args.task, json.loads(raw.decode("utf-8-sig")))
        print("accepted")
    else:
        run = jobs.read(args.run)
        if run["status"] != "waiting":
            print(json.dumps({"status": run["status"]}))
            return
        print(json.dumps({k: t["messages"] for k, t in jobs.pending(run).items()}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, RecursionError, jobs.Conflict):
        sys.exit("Cannot process task. Check run id, state, JSON schema and evidence.")
