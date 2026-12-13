"""Evaluate first-choice guidance retrieval, using only original controlled queries."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import statistics
import time
import xml.etree.ElementTree as ET

import numpy as np

from guidance import NOTES
from retrieval import METHODS, Index, affinity, reciprocal, rerank, tokenize

# Each case has ONE preferred guidance note. Related guidance gets no credit.
CASES = [
    ("input", "A text entry has caption but no matching label for its id", "H44"),
    ("select", "How to tie the prompt to a select menu?", "H44"),
    ("textarea", "Multi-line textbox is missing its caption", "H44"),
    ("button", "Control has no room for visible text at all", "ARIA14"),
    ("link", "Name is built from two elements using aria-labelledby", "ARIA16"),
    ("input", "ID points at missing caption via labelledby", "ARIA16"),
    ("frame", "Embedded payment page is anonymous", "H64"),
    ("frame", "Untitled frame containing a video", "H64"),
    ("link", "Screen reader says link with no destination words", "H30"),
    ("link", "Anchor has a URL but no child text", "H30"),
    ("image", "No alt was supplied on an informative photograph", "H37"),
    ("image", "Graphic showing a product needs a summary", "H37"),
    ("image", "Background flourish is just ornamental", "H67"),
    ("image", "Spacer must be skipped when reading aloud", "H67"),
    ("input", "What is the action for this image submit input?", "H36"),
    ("button", "Speech users see Pay but the accessible name says Checkout", "SC253"),
    ("textarea", "Mismatch between spoken and visible wording", "SC253"),
    ("button", "How should I identify a button with only an SVG?", "APG-button"),
    ("button", "Screen reader doesn't announce what happens on activation", "APG-button"),
    ("link", "Only a clickable logo leads to the homepage", "functional"),
    ("image", "Printer image is used to start printing", "functional"),
    ("input", "Hint for date format disappears on first keystroke", "placeholder"),
    ("textarea", "A placeholder is the only clue to what to enter", "placeholder"),
    ("image", "How to present the data in a bar graph?", "complex"),
    ("image", "Communicate relationships from a process diagram", "complex"),
    ("input", "Multiple checkboxes share one question", "H71"),
    ("input", "A radio group has no legend", "H71"),
    ("button", "Expose widget state changes programmatically", "SC412"),
    ("button", "Este botón no tiene nombre", "APG-button"),
    ("link", "El enlace se anuncia vacío", "H30"),
    ("image", "Un dibujo que es solo decorativo", "H67"),
    ("input", "Le champ de saisie ne possède pas d'étiquette", "H44"),
    ("frame", "Il manque le titre du cadre intégré", "H64"),
    ("button", "Ce bouton n'a aucun nom", "APG-button"),
    ("link", "لا يوجد نص للرابط", "H30"),
    ("image", "الصورة تحتاج إلى وصف", "H37"),
    ("input", "خيارات متعددة في مجموعة واحدة", "H71"),
]


# Additional terse cases authored after frozen reranker changes.
TRANSFER = [
    ("input", "required field first_name", "H44"),
    ("select", "Countries in a list", "H44"),
    ("input", "format eg. 12/31/2027 disappears", "placeholder"),
    ("textarea", "What if the example doubles as my label?", "placeholder"),
    ("link", "aria-labelledby unresolved", "ARIA16"),
    ("button", "Save disk icon no lettering", "APG-button"),
    ("image", "Thumbnail is the only route to a full resolution version", "functional"),
    ("link", "Commercial site masthead logo linked", "functional"),
    ("frame", "Stripe checkout embed", "H64"),
    ("button", "No text for <input type='image'>", "H36"),
    ("button", "Visible text says Send. Screen reader reads next step", "SC253"),
    ("input", "No prompt to explain which radio set belongs to whom", "H71"),
    ("button", "Visually toggles without reporting status", "SC412"),
    ("image", "Population pyramid over three decades", "complex"),
    ("image", "فاصل زخرفي", "H67"),
    ("image", "Une photo de famille sans légende", "H37"),
    ("link", "Destino desconocido", "H30"),
    ("button", "Sans espace pour afficher un libellé", "ARIA14"),
]


def transpose(query: str) -> str:
    """Swap two distinct letters nearest the middle of the longest eligible word."""
    words = sorted(re.finditer(r"[^\W\d_]{4,}", query), key=lambda m: -len(m[0]))
    for match in words:
        word = match[0]
        for i in sorted(range(len(word) - 1), key=lambda i: abs(2 * i + 2 - len(word))):
            if word[i] != word[i + 1]:
                start = match.start() + i
                return query[:start] + word[i + 1] + word[i] + query[start + 2:]
    return query


def check_splits() -> None:
    training = {tuple(tokenize(p)) for note in NOTES for p in (*note.prompts, note.title)}
    dev = {tuple(tokenize(q)) for _, q, _ in CASES}
    transfer = {tuple(tokenize(q)) for _, q, _ in TRANSFER}
    noisy = {tuple(tokenize(transpose(q))) for _, q, _ in TRANSFER}
    assert dev.isdisjoint(transfer) and training.isdisjoint(dev | transfer | noisy)
    assert len(dev) == len(CASES) and len(transfer) == len(TRANSFER)
    assert {label for _, _, label in CASES + TRANSFER} <= {n.id for n in NOTES}


def ranked_ids(scores: np.ndarray) -> list[str]:
    return [NOTES[i].id for i in np.argsort(-scores, kind="stable") if scores[i] > 0]


def metrics(ranks: list[float]) -> list[float]:
    return [sum(r <= 1 for r in ranks) / len(ranks),
            sum(r <= 3 for r in ranks) / len(ranks),
            statistics.mean(1 / r for r in ranks)]


def ablate(idx: Index) -> None:
    """Remove one or both rank contributions, always applying the same graph policy."""
    noisy = [(k, transpose(q), target) for k, q, target in TRANSFER]
    print(f"Transpositions changed {sum(a != b for a, b in zip(TRANSFER, noisy))}/{len(noisy)} queries")
    print("Split       Branches     R@1     R@3     MRR   Top-3 misses (case numbers)")
    for split, cases in (("transfer", TRANSFER), ("typo", noisy)):
        ranks: dict[str, list[float]] = {name: [] for name in ("neither", "lexical", "dense", "both")}
        for kind, query, target in cases:
            lexical = reciprocal(idx.expanded.score(query))
            dense = reciprocal(idx.rank(query, kind, "dense"))
            signals = (np.zeros_like(dense), lexical, dense, dense + lexical)
            for name, signal in zip(ranks, signals, strict=True):
                scores = rerank(signal, kind, query)
                if name == "both":
                    np.testing.assert_array_equal(scores, idx.rank(query, kind))
                order = ranked_ids(scores)
                ranks[name].append(order.index(target) + 1 if target in order else float("inf"))
        for name, values in ranks.items():
            misses = [i for i, rank in enumerate(values, 1) if rank > 3]
            print(f"{split:11s} {name:9s} " + " ".join(f"{m:7.3f}" for m in metrics(values))
                  + f"   {misses}")


def evaluate(keep_details: bool = False, development: bool = False) -> dict[str, list[float]]:
    cases = CASES if development else TRANSFER
    check_splits()
    start = time.perf_counter()
    idx = Index()
    print(f"Fit and index {time.perf_counter()-start:.3f} s")
    print(f"Training loss {idx.encoder.loss[0]:.3f} -> {idx.encoder.loss[-1]:.3f}")
    print(f"Notes {len(NOTES)}, {'development' if development else 'transfer'} queries {len(cases)}")
    print("Method        R@1     R@3     MRR    median ms")
    results = {}
    for method in ("graph", *METHODS):
        ranks = []
        latencies = []
        detail = []
        for case_number, (kind, query, expected) in enumerate(cases, 1):
            start = time.perf_counter()
            if method == "graph":
                scores = np.array([affinity(kind, i) for i in range(len(NOTES))])
            else:
                scores = idx.rank(query, kind, method)
            order = ranked_ids(scores)
            latencies.append((time.perf_counter() - start) * 1000)
            rank = order.index(expected) + 1 if expected in order else float("inf")
            ranks.append(rank)
            if rank != 1:
                detail.append(f"{case_number} {expected} {order[:3]}")
        results[method] = metrics(ranks)
        print(f"{method:10s} " + " ".join(f"{x:7.3f}" for x in results[method])
              + f"  {statistics.median(latencies):8.3f}")
        if keep_details:
            print("\n".join(detail))
    return results


def chart(results: dict[str, list[float]], path: Path) -> None:
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 800 420",
                     role="img", attrib={"aria-labelledby": "heading"})
    ET.SubElement(svg, "title", id="heading").text = "Recall at three by retrieval method"
    ET.SubElement(svg, "rect", width="800", height="420", fill="#f6f7f9")
    style = {"font-family": "Arial, sans-serif", "font-size": "19"}
    ET.SubElement(svg, "text", x="30", y="48", fill="#14263a",
                  attrib={**style, "font-size": "26"}).text = "Preferred guidance in the first three results"
    labels = ["Graph only", "BM25", "Expanded BM25", "Dense", "Rank fusion", "Graph rerank"]
    for i, (label, metrics) in enumerate(zip(labels, results.values())):
        y = 98 + 46 * i
        ET.SubElement(svg, "text", x="30", y=str(y), fill="#14263a", attrib=style).text = label
        ET.SubElement(svg, "rect", x="218", y=str(y - 18), height="20", width="454", fill="#e2e6ed")
        ET.SubElement(svg, "rect", x="218", y=str(y - 18), height="20",
                      width=f"{454 * metrics[1]:.1f}", fill="#126358" if i == 5 else "#345197")
        ET.SubElement(svg, "text", x="694", y=str(y), fill="#14263a",
                      attrib=style).text = f"{metrics[1]:.1%}"
    ET.SubElement(svg, "text", x="30", y="391", fill="#364354",
                  attrib={**style, "font-size": "17"}).text = (
        f"{len(TRANSFER)} synthetic queries   /   {len(NOTES)} evidence notes   /   One preferred note per query")
    ET.ElementTree(svg).write(path, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chart", action="store_true", help="Write docs/search.svg")
    parser.add_argument("--details", action="store_true", help="Show non-first-place cases")
    parser.add_argument("--dev", action="store_true", help="Score the 37 development cases")
    parser.add_argument("--ablate", action="store_true", help="Run paired graph and typo checks")
    args = parser.parse_args()
    if args.ablate:
        if args.dev or args.details or args.chart:
            parser.error("Run --ablate separately on the transfer set")
        check_splits()
        ablate(Index())
        raise SystemExit(0)
    if args.dev and args.chart:
        parser.error("The chart is reserved for the transfer split")
    results = evaluate(args.details, args.dev)
    if args.chart:
        chart(results, Path(__file__).resolve().parent / "docs" / "search.svg")
