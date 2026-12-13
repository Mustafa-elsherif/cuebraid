"""Measure CPU checks on original synthetic pages, with no inference."""
import json
import statistics
from time import perf_counter
import tracemalloc

import agents
import retrieval


def measure(n):
    controls = "".join(f'<label>Item {i}</label><input id="f{i}">\n' for i in range(n))
    html = "<section>\n" + controls + "</section>"
    times = []
    for trial in range(5):
        run = dict(stage="intake", html=html, events=[], mode="review", name="page.html")
        start = perf_counter()
        agents.advance(run)
        times.append((perf_counter() - start)*1000)
        assert len(run["findings"]) == n and all(f["verified"] for f in run["findings"])
    tracemalloc.start()
    run["stage"] = "intake"
    agents.advance(run)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {"controls": n, "median_ms": round(statistics.median(times),2),
            "worst_ms": round(max(times),2), "traced_peak_bytes": peak}


if __name__ == "__main__":
    retrieval.index()
    for count in (1, 10, 40):
        print(json.dumps(measure(count)))
