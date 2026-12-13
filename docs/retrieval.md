# Evidence retrieval

An element's category narrows the search. The wording tells us whether a control needs a label association, a different alternative for a graphic, or a more specific technique. Reviewers can follow a source link and examine exactly what evidence reached a specialist.

```text
                           ┌─ BM25 over expanded notes ─┐
query → normalize tokens ──┤                            ├─ reciprocal rank fusion ─┐
                           └─ trained dual encoder ─────┘                          │
                                                                                  ▼
element → family → applicable topics → primary technique ───────────────────→ rerank → notes
```

## Reproduce

Run in the project root with Python and NumPy installed.

```sh
python -m unittest -v test_retrieval
python eval_search.py --details
python eval_search.py --dev
python eval_search.py --ablate
python eval_search.py --chart
```

The chart command overwrites only docs/search.svg. The evaluation fits a fresh index. Neither the fit nor retrieval needs network access. The public function accepts up to 1,024 query characters and returns up to k summaries. A frame currently has only one applicable note. Empty evidence for an unknown kind and empty query is expected. The score is a ranking priority and carries no probability interpretation.

```python
from retrieval import search

for note in search("placeholder alone disappears", "input"):
    print(note["id"], note["title"], note["url"])
```

## Data and model

The [catalog](../guidance.py) contains 15 original English summaries pointing to W3C WAI pages, including [visible labels](https://www.w3.org/WAI/WCAG22/Techniques/html/H44), [placeholder guidance](https://www.w3.org/WAI/tutorials/forms/instructions/) and [functional images](https://www.w3.org/WAI/tutorials/images/functional/). The team's summaries, typed links and 107 original prompts are part of this project's licensed sources. Linked documents belong to their publishers. No guidance pages, pretrained weights, customer inputs or benchmark datasets were imported. A summary alone cannot establish WCAG conformance.

Each note has manually assigned topics and practice queries covering English, Arabic, French and Spanish. Prompt coverage is uneven. A selection of phrases in these languages cannot establish robust multilingual understanding.

* **Lexical.** Case-fold, decompose Unicode and remove combining marks. Compute BM25 with k1 = 1.2 and b = 0.75 using each distinct query word once. The expanded index appends training prompts to the titles and summaries.
* **Dense.** Learn a shared 32-dimensional projection over IDF-weighted words and boundary character trigrams. The query tower sees prompts and note titles. The document tower sees IDs, titles and summaries. Normalize both outputs and optimize cross-entropy over all 15 documents for each query, with temperature 0.12. NumPy updates both sides of the shared embedding table over 24 full-batch steps at learning rate 0.30, initialized with seed 2026. Cosine similarity supports matching trained paraphrases without overlapping words. This compact encoder cannot reason about negation or semantic distinctions absent from training.
* **Fusion.** Add reciprocal ranks of positive dense and expanded lexical scores. Ties use their mean rank. Offset 3 with zero-based ranks keeps the top few notes influential.
* **Reranking.** Infer applicable guidance from element → family → note edges. Exclude unrelated families and give the primary note a 0.29 bonus. Inherited topics receive 60% of that bonus and generic interactive guidance receives 30%. A subtype check restricts H36 to image submitters based on the query. For a supported element, ensure the primary technique appears in the first three. This policy can displace a more specific note. It cannot recover from every incorrect element classification.

The 15-document index uses exact scoring. The first request trains once per cached process. A local CPU measurement took 0.146 s for fitting and indexing, with a 6,434,816-byte increase in process resident memory after imports in one run. Embedding and document arrays accounted for 395,776 bytes. Memory deltas include allocator effects and are not peak usage. Neither GPU kernels nor model downloads are necessary for this index.

## Controlled results

![Recall at three on synthetic queries](search.svg)

A single run on Python 3.12 and NumPy 2.5.5 yielded the following values. Reported medians cover ranking and sorting only, excluding startup and subsequent model inference.

| Method | Recall@1 | Recall@3 | Mean reciprocal rank | Median ms |
|---|---:|---:|---:|---:|
| Graph alone | .333 | .500 | .503 | .020 |
| BM25 | .278 | .389 | .351 | .042 |
| BM25 with training prompts | .444 | .722 | .594 | .074 |
| Learned embeddings | .500 | .722 | .621 | .101 |
| Rank fusion | .611 | .722 | .688 | .226 |
| Graph reranking | .778 | .944 | .856 | .281 |

All cases in [eval_search.py](../eval_search.py) are original synthetic checks. Each query has one preferred note, so recall is the fraction containing that note in the first k results. Other plausible guidance receives no credit. A missing preferred note contributes zero reciprocal rank. Ties in final output follow catalog order.

The initial 37 prompts became development cases when inspection revealed off-topic guidance for generic buttons. That prompted the image-submitter restriction and reserved primary slot. After those changes we authored 18 distinct, shorter transfer cases and evaluated the frozen logic. The transfer queries are excluded from training and checked for exact normalized matches to training prompts. The same authors, topics and some vocabulary recur, which can inflate performance. This sample supports neither population estimates nor claims of real-world effectiveness.

The full pipeline returned the preferred note first on 14 of 18 cases and in the first three on 17. For the population pyramid it missed the need for a detailed explanation. An Arabic decorative separator and a disappearing example prompt also fell below first place. The dense component alone tied expanded BM25 on recall at three. Fusion helped first place, while much of the gain at three came from the applicability graph. A larger independent study should include real audit reports, controls without relevant evidence, an unseen site split and multiple expert assessors.

### What does each branch add?

The `--ablate` experiment holds the final graph policy fixed and drops one or both reciprocal rank contributions without rescaling. The earlier “Graph alone” baseline uses raw topic affinity. The “Neither” row below also applies the image-submitter rule and primary-slot policy. Both use the same catalog order for ties.

| Branches feeding the graph | First of 18 | Top three of 18 | MRR | Top three with a typo |
|---|---:|---:|---:|---:|
| Neither | 7 | 11 | .561 | 11 |
| Expanded BM25 | 13 | 17 | .838 | 16 |
| Dense | 12 | 17 | .792 | 16 |
| Both | 14 | 17 | .856 | 16 |

Expanded BM25 with the graph matched the full system at three and trailed by one first-place result. The typo check swaps adjacent distinct letters near the center of the longest eligible word in each query, keeping the kind and label fixed. All 18 queries changed. The full system lost the placeholder case and still missed the population pyramid. These paired perturbations test sensitivity on familiar examples and add no independent evidence about field performance.

### Optional GPU comparison

With a CUDA-enabled PyTorch environment and NumPy, run `python gpu_eval.py`. The script fits the same encoder on CPU and sends its weights and document vectors to CUDA. A batched weighted embedding bag projects query features, followed by normalization and dense scoring in float32. The application still uses NumPy. PyTorch is only needed for this benchmark.

On an RTX 4060 Laptop GPU with PyTorch 2.8.0+cu128, Python 3.12.10 and NumPy 2.5.5, the maximum absolute difference from NumPy float64 was 1.03 × 10⁻⁷ across 1,125 scores. After CPU fusion and graph ranking, the ordered first three results agreed for all 37 development queries, 18 transfer queries, 18 typo variants and two empty feature bags.

| Dense computation | One query | Batch of 18 |
|---|---:|---:|
| NumPy reference, sequential | 0.118 ms | 3.304 ms |
| PyTorch CUDA, batched | 0.624 ms | 1.713 ms |

These are median wall times over 21 warm iterations after three warmups, including tokenization, input transfer and score return. CUDA calls were synchronized. They exclude fitting, model transfer, lexical and graph ranking, and language-model inference. The one-query case uses the first transfer query. Precision, implementation and batching differ, so the table cannot isolate the hardware effect. Peak CUDA tensor allocation was 8,741,888 bytes across the benchmark, excluding driver and context overhead. At the interactive single-query size the CPU path was faster.
