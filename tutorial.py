"""Build or verify the public, example-only review tutorial from the actual ranker."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import shutil

import agents
import markup


def example(name):
    html = Path("examples", name).read_text(encoding="utf8")
    run = dict(stage="intake", mode="ranked", events=[], name=name, html=html)
    agents.advance(run)
    fields = ("id", "kind", "line", "issue", "snippet", "proposal", "before", "after",
              "evidence", "reason", "verified")
    findings = [{key: f[key] for key in fields} for f in run["findings"]]
    ids = [f["id"] for f in findings if f["verified"]]
    if len(ids) != 4:
        raise ValueError("Review tutorial content after ranker changes.")
    patches = {}
    for size in range(1, len(ids) + 1):
        for chosen in combinations(ids, size):
            patches[",".join(chosen)] = markup.patch(name, html, run["findings"], chosen)
    return dict(name=name, html=html, findings=findings, patches=patches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = [example(name) for name in ("booking.html", "library.html")]
    dest = Path("docs", "tutorial.json")
    logo = Path("docs", "logo.svg")
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if args.write:
        dest.write_bytes(encoded)
        shutil.copyfile("web/logo.svg", logo)
    assert logo.read_bytes() == Path("web/logo.svg").read_bytes()
    assert dest.read_bytes() == encoded, "Regenerate and inspect with python tutorial.py --write"
    print("Two offline reviews and 30 independently checked patch combinations match.")
