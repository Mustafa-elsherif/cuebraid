"""Batch intake and drift-checked SARIF or patch export for local integrations."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys


def api(port, path, payload=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        conn.request("POST" if payload else "GET", "/api/v1/runs" + path,
                     json.dumps(payload) if payload else None,
                     {"Authorization": "Bearer " + os.environ["CUE_TOKEN"],
                      "Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read()
        if response.status not in (200, 202):
            raise ValueError("Request rejected (%d). Check token, limits and run state." % response.status)
        return data if path.endswith("/patch") else json.loads(data)
    finally:
        conn.close()


def sarif(run):
    results = []
    for f in run["findings"]:
        location = {"artifactLocation": {"uri": run["name"]}, "region": {"startLine": f["line"]}}
        results.append({"ruleId": "name-" + f["kind"], "level": "warning",
                        "message": {"text": f["issue"]}, "locations": [{"physicalLocation": location}],
                        "properties": {"finding": f["id"], "guidance": [h["url"] for h in f["evidence"]],
                                       "approved": f["id"] in run["approved"]}})
    return {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "Cuebraid"}},
                                         "results": results}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8877)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("submit")
    create.add_argument("files", nargs="+", type=Path)
    create.add_argument("--mode", choices=["review", "ranked", "local", "worker"], default="review")
    for kind in ("sarif", "patch"):
        export = sub.add_parser(kind)
        export.add_argument("run")
        export.add_argument("source", type=Path)
        export.add_argument("destination", type=Path)
    args = parser.parse_args()
    if not os.environ.get("CUE_TOKEN"):
        sys.exit("Set the same private CUE_TOKEN as the running studio.")
    if args.action == "submit":
        if len(args.files) > 20 or len(set(f.name for f in args.files)) != len(args.files):
            sys.exit("Submit at most 20 distinct base names.")
        for f in args.files:
            if not f.is_file() or f.is_symlink() or f.stat().st_size > 400000 or f.suffix != ".html":
                sys.exit("Select small regular HTML files.")
            payload = dict(name=f.name, html=f.read_bytes().decode("utf8"), mode=args.mode)
            run = api(args.port, "", payload)
            print(json.dumps({"id": run["id"], "name": run["name"]}), flush=True)
        return
    if not re.fullmatch("[a-f0-9]{24}", args.run):
        sys.exit("Invalid run identifier.")
    route = "/" + args.run
    run = api(args.port, route)
    if run["status"] not in {"review", "approved"}:
        sys.exit("Wait for review.")
    if (args.source.name != run["name"] or not args.source.is_file() or args.source.is_symlink()
            or args.source.stat().st_size > 400000
            or hashlib.sha256(args.source.read_bytes()).hexdigest() != run["sha256"]):
        sys.exit("Input changed. Start another review.")
    if args.action == "sarif":
        output = json.dumps(sarif(run), indent=2).encode()
    else:
        output = api(args.port, route + "/patch")
    with args.destination.open("xb") as file:
        file.write(output)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, http.client.HTTPException) as error:
        sys.exit(str(error))
