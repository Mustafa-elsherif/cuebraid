"""Optional CUDA evaluation of the fitted retriever. No downloads or service startup."""
from __future__ import annotations

import statistics
import sys
import time

import numpy as np

from eval_search import CASES, TRANSFER, check_splits, ranked_ids, transpose
from retrieval import Encoder, Index, features, reciprocal, rerank


def pack(encoder: Encoder, queries: list[str]) -> tuple[list[int], list[int], list[float]]:
    """One embedding bag per query. Repeated offsets preserve empty queries."""
    offsets = [0]
    indices, weights = [], []
    for query in queries:
        for term, weight in features(query).items():
            if term in encoder.vocab:
                index, idf = encoder.vocab[term]
                indices.append(index)
                weights.append(weight * idf)
        offsets.append(len(indices))
    return indices, offsets, weights


def main() -> None:
    try:
        import torch
    except ImportError:
        sys.exit("This optional benchmark requires CUDA-enabled PyTorch.")
    if not torch.cuda.is_available():
        sys.exit("CUDA unavailable. Use eval_search.py for CPU evaluation.")
    print("Python", sys.version.split()[0], "NumPy", np.__version__, "PyTorch", torch.__version__)
    print("CUDA", torch.version.cuda, torch.cuda.get_device_name())
    check_splits()
    idx = Index()
    encoder = idx.encoder
    torch.cuda.reset_peak_memory_stats()
    matrix = torch.as_tensor(encoder.matrix, device="cuda", dtype=torch.float32)
    docs = torch.as_tensor(encoder.docs, device="cuda", dtype=torch.float32)

    @torch.inference_mode()
    def cuda_scores(queries: list[str]) -> np.ndarray:
        ids, offsets, weights = pack(encoder, queries)
        raw = torch.nn.functional.embedding_bag(
            torch.tensor(ids, device="cuda", dtype=torch.long), matrix,
            torch.tensor(offsets, device="cuda", dtype=torch.long),
            mode="sum", include_last_offset=True,
            per_sample_weights=torch.tensor(weights, device="cuda", dtype=matrix.dtype))
        vectors = torch.nn.functional.normalize(raw, dim=1, eps=1e-6)
        return (vectors @ docs.T).cpu().numpy()

    def cpu_scores(queries: list[str]) -> np.ndarray:
        return np.stack([idx.rank(q, "", "dense") for q in queries])

    cases = [(kind, q) for kind, q, _ in CASES + TRANSFER]
    cases += [(kind, transpose(q)) for kind, q, _ in TRANSFER]
    cases += [("input", ""), ("unknown", "…")]
    texts = [query for _, query in cases]
    reference = cpu_scores(texts)
    scores = cuda_scores(texts)
    print("Dense scores", scores.shape, "max absolute deviation", np.max(abs(reference - scores)))
    if not np.isfinite(scores).all():
        raise ValueError("Nonfinite CUDA output")
    np.testing.assert_allclose(scores, reference, rtol=0., atol=1e-5)
    for (kind, query), dense in zip(cases, scores, strict=True):
        fused = reciprocal(dense) + reciprocal(idx.expanded.score(query))
        order = ranked_ids(rerank(fused, kind, query))[:3]
        np.testing.assert_equal(order, ranked_ids(idx.rank(query, kind))[:3])
    print("Ordered hybrid top-three parity for", len(cases), "queries")
    print("Dense path median ms over 21 warm runs, with tokenization and score return")
    for size in (1, len(TRANSFER)):
        batch = [q for _, q, _ in TRANSFER[:size]]
        for name, score in (("numpy", cpu_scores), ("cuda", cuda_scores)):
            for _ in range(3):
                score(batch)
            times = []
            for _ in range(21):
                if name == "cuda":
                    torch.cuda.synchronize()
                start = time.perf_counter()
                score(batch)
                if name == "cuda":
                    torch.cuda.synchronize()
                times.append(1000 * (time.perf_counter() - start))
            print(f"{name:5s} {size:2d} queries  {statistics.median(times):.3f} ms")
    print("Peak allocated CUDA tensor bytes", torch.cuda.max_memory_allocated())


if __name__ == "__main__":
    main()
