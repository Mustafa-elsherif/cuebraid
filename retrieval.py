"""Offline hybrid evidence retrieval with a trainable shared-weight dual encoder."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import math
import re
import unicodedata
from typing import Literal, TypedDict

import numpy as np

from guidance import NOTES


class Hit(TypedDict):
    id: str
    title: str
    text: str
    score: float
    url: str


Method = Literal["bm25", "expanded", "dense", "fusion", "hybrid"]
METHODS: tuple[Method, ...] = ("bm25", "expanded", "dense", "fusion", "hybrid")

# Two-hop applicability graph. Elements inherit the topics of their families.
FAMILIES = {
    "input": ("entry", "choice"), "textarea": ("entry",),
    "select": ("choice",), "button": ("action",), "link": ("navigation",),
    "image": ("graphic",), "frame": ("embed",),
}
PRIMARY = {
    "entry": "H44", "choice": "H44", "action": "APG-button",
    "navigation": "H30", "embed": "H64", "graphic": "H37",
}


def tokenize(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c)))


def features(text: str) -> dict[str, float]:
    """Weighted token and boundary subword features, shared across languages."""
    terms: dict[str, float] = {}
    for token in tokenize(text):
        terms[token] = 1.0
        padded = "^" + token + "$"
        for pos in range(len(token)):
            terms["#" + padded[pos:pos + 3]] = 0.25
    return terms


def unit(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    norm = np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-6)
    return x / norm, norm


class Encoder:
    """Fit a shared embedding bag using in-batch contrastive negatives.

    The document side sees only title and summary. Each example must select
    the corresponding document over all other documents. No eval data enters.
    """

    def __init__(self, documents: list[str]):
        texts = list(documents)
        targets = list(range(len(documents)))
        for i, note in enumerate(NOTES):
            prompts = (*note.prompts, note.title)
            texts.extend(prompts)
            targets.extend([i] * len(prompts))
        bags = [features(text) for text in texts]
        counts = Counter(term for bag in bags for term in bag)
        self.vocab = {term: (i, math.log1p(len(texts) / count))
                      for i, (term, count) in enumerate(counts.items())}
        # COO representation, no external sparse matrix library required.
        triples = [(row, i, weight * idf)
                   for row, bag in enumerate(bags)
                   for token, weight in bag.items()
                   for i, idf in (self.vocab[token],)]
        rows, cols, values = map(np.asarray, zip(*triples))
        values = values[:, None]
        matrix = np.random.default_rng(2026).normal(0., .05, (len(self.vocab), 32))
        n = len(documents)
        self.loss: list[float] = []
        for _ in range(24):
            raw = np.zeros((len(texts), 32))
            np.add.at(raw, rows, matrix[cols] * values)
            vectors, norm = unit(raw)
            logits = (vectors[n:] @ vectors[:n].T) / .12
            probs = np.exp(logits - logits.max(axis=1, keepdims=True))
            probs /= probs.sum(axis=1, keepdims=True)
            positive = (np.arange(len(probs)), targets[n:])
            self.loss.append(float(-np.log(probs[positive]).mean()))
            probs[positive] -= 1
            # Backpropagate through both towers and their shared embedding table.
            grad = np.vstack([probs.T @ vectors[n:], probs @ vectors[:n]]) / (.12 * len(probs))
            grad = (grad - vectors * (grad * vectors).sum(axis=1, keepdims=True)) / norm
            np.add.at(matrix, cols, -.30 * values * grad[rows])
        self.matrix = matrix
        self.docs = np.vstack([self.encode(doc) for doc in documents])

    def encode(self, text: str) -> np.ndarray:
        raw = np.zeros((1, 32))
        for term, weight in features(text).items():
            if term in self.vocab:
                i, idf = self.vocab[term]
                raw[0] += self.matrix[i] * weight * idf
        return unit(raw)[0][0]


class BM25:
    def __init__(self, documents: list[str]):
        self.counts = [Counter(tokenize(doc)) for doc in documents]
        df = Counter(term for doc in self.counts for term in doc)
        self.idf = {t: math.log(1 + (len(documents) - n + .5) / (n + .5))
                    for t, n in df.items()}
        lengths = [doc.total() for doc in self.counts]
        mean_length = sum(lengths) / len(lengths)
        self.norms = [1.2 * (.25 + .75 * length / mean_length) for length in lengths]

    def score(self, query: str) -> np.ndarray:
        terms = dict.fromkeys(tokenize(query))
        return np.array([sum(self.idf.get(term, 0.) * doc[term] * 2.2 / (doc[term] + norm)
                             for term in terms) for doc, norm in zip(self.counts, self.norms)])


def reciprocal(scores: np.ndarray) -> np.ndarray:
    # Average rank for ties, including partial matches. Ignore nonpositive evidence.
    positive = scores > 0
    result = np.zeros(len(scores))
    for i in np.flatnonzero(positive):
        rank = (scores > scores[i]).sum() + .5 * ((scores == scores[i]).sum() - 1)
        result[i] = 1 / (3 + rank)
    return result


def affinity(kind: str, i: int) -> float:
    families = FAMILIES.get(kind, ())
    note = NOTES[i]
    if any(note.id == PRIMARY[f] for f in families):
        return 1.
    if any(f in note.topics.split() for f in families):
        return .6
    if "interactive" in note.topics and kind not in ("image", "frame") and families:
        return .3
    return 0.


def rerank(scores: np.ndarray, kind: str, query: str) -> np.ndarray:
    """Restrict by element family and reserve a slot for the primary topic."""
    if kind not in FAMILIES:
        return scores
    graph = np.array([affinity(kind, i) for i in range(len(NOTES))])
    image_submitter = kind in ("input", "button") and re.search(
        r"\b(type\W+image|image\W+(input|submit)|submit\W+image)\b", query, re.I)
    for i, note in enumerate(NOTES):
        if note.id == "H36":
            graph[i] = 1. if image_submitter else 0.
        elif graph[i] == 1. and image_submitter:
            graph[i] = .6
    ranked = np.where(graph > 0, scores + .29 * graph, 0.)
    # If specific topics take all available places, retain the general technique.
    third = np.sort(ranked)[-3]
    primary = int(graph.argmax())
    if ranked[primary] <= third:
        ranked[primary] = third + 1e-5
    return ranked


class Index:
    def __init__(self):
        docs = [f"{note.id} {note.title} {note.text}" for note in NOTES]
        self.raw = BM25(docs)
        self.expanded = BM25([doc + " " + " ".join(n.prompts) for doc, n in zip(docs, NOTES)])
        self.encoder = Encoder(docs)

    def rank(self, query: str, kind: str, method: Method = "hybrid") -> np.ndarray:
        if method == "bm25":
            return self.raw.score(query)
        if method == "expanded":
            return self.expanded.score(query)
        dense = self.encoder.docs @ self.encoder.encode(query)
        if method == "dense":
            return dense
        lexical = self.expanded.score(query)
        fused = reciprocal(dense) + reciprocal(lexical)
        if method == "fusion":
            return fused
        if method != "hybrid":
            raise ValueError("Unknown retrieval method")
        # Exact search is cheap on this catalog. Rerank every document, including
        # those reachable by a graph path alone, to handle no-overlap metadata.
        return rerank(fused, kind, query)


@lru_cache(maxsize=1)
def index() -> Index:
    return Index()


def search(query: str, kind: str, k: int = 3) -> list[Hit]:
    """Return up to k guidance notes. Scores are priorities, not probabilities."""
    if type(k) is not int or k < 0:
        raise ValueError("k must be a non-negative integer")
    scores = index().rank(query[:1024], kind)
    result: list[Hit] = []
    for i in np.argsort(-scores, kind="stable")[:k]:
        if scores[i] <= 0:
            break
        note = NOTES[i]
        result.append(Hit(id=note.id, title=note.title, url=note.url, text=note.text,
                          score=round(float(scores[i]), 6)))
    return result
