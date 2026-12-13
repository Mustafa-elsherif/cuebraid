"""Paired end-to-end checks, including abstentions and exact phrase overlap."""
import json
from pathlib import Path

import agents
import ranking


def evaluate():
    cases = json.loads(Path(__file__).with_name("examples").joinpath("ranking.json").read_bytes())
    assert len({c["html"] for c in cases}) == len(cases) == 30
    training = {tuple(ranking.words(s)) for s in ranking.SPECIFIC + ranking.VAGUE}
    records = []
    for i, case in enumerate(cases, 1):
        for mode in ("review", "ranked"):
            run = dict(stage="intake", html=case["html"], name="case.html", events=[], mode=mode)
            agents.advance(run)
            assert run["stage"] == "review" and len(run["findings"]) == 1
            finding = run["findings"][0]
            overlap = any(tuple(ranking.words(v)) in training for v in finding["candidates"])
            actual = finding["proposal"] if finding["verified"] else ""
            records.append((mode, overlap, case["expected"], actual))
            if actual != case["expected"]:
                print(i, mode, "wrong edit" if actual else "missed edit")
    for subset in ("all", "no exact training phrase"):
        for mode in ("review", "ranked"):
            pairs = [(y, a) for m, overlap, y, a in records
                     if m == mode and (subset == "all" or not overlap)]
            print(subset, mode, json.dumps({
                "n": len(pairs), "matches": sum(y == a for y, a in pairs),
                "correct_edits": sum(bool(a) and a == y for y, a in pairs),
                "wrong_edits": sum(bool(a) and a != y for y, a in pairs),
                "correct_holds": sum(not y and not a for y, a in pairs),
                "missed_edits": sum(bool(y) and not a for y, a in pairs)}))


if __name__ == "__main__":
    evaluate()
