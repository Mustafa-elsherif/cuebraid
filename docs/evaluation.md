# Evaluation record

All fixtures and training phrases are original and synthetic. There are no customer results, conformance scores or validated productivity gains. An included benchmark should be treated as a regression test once its outcomes guide changes.

## Retrieval

Run `python eval_search.py --details` and see [query splits, training and metrics](retrieval.md). Six configurations use the same 15 guidance cards. The full retriever placed the preferred source in the first three on 17 of 18 transfer queries. The dense and expanded lexical versions each managed 13. Graph constraints matter strongly. There is no evidence here that embeddings alone beat a strong lexical baseline.

## End-to-end decisions

Two pages each require four author-supported names and two holds. Exact agreement counts both edits and holds. Wrong proposals include changes where a hold was expected. A model choice must still pass the structural gate to count. Expected labels were specified before worker submissions and withheld from inference contexts.

| Page | Path | Model requests | Decisions matching key | Wrong proposals |
|---|---|---:|---:|---:|
| Booking | Rules | 0 | 5/6 | 0 |
| Booking | One model request | 1 | 6/6 | 0 |
| Booking | Planner, specialists and critic | 5 | 6/6 | 0 |
| Library | Rules before generic phrase fix | 0 | 4/6 | 1 |
| Library | Rules after fix | 0 | 5/6 | 0 |
| Library | Planner, specialists and critic | 5 | 6/6 | 0 |

The external worker path used live language model responses delivered by a supervising operator via standard input. The workers were given the queued requests without source code or the answer key. New contexts separated planning, specialist work and criticism. A single context handled the three specialist packets within each trial. The execution environment did not pin the serving model revision, sampling or token usage. No answers are embedded in the application. These are observed trials, not a reproducible claim about any particular offline model. The local llama.cpp adapter was not exercised against real weights.

Each multi-role run accepted five task responses in five submissions. Across them, 20 of 20 specialist and critic calls cited an ID actually retrieved for that finding. This measures citation membership, not whether an expert would agree with each interpretation. The library trial took 117.34 seconds from API receipt to review including operator scheduling and polling. Four selected changes passed a separate Git apply check on a copy, including an Arabic control name. The booking trial used separate scheduler invocations. Re-reading a saved run is not an inference latency measurement.

The extra roles did not improve the clean booking score over a single call. In a separate controlled fault test we injected a technically admissible but generic “Click here” link proposal. Structural checks alone allowed it. An isolated model critic vetoed it with a destination-specific explanation. This demonstrates a possible recovery, not an estimated success rate. The rules path now withholds a small English set of generic cues after the library regression. The earlier booking run also preceded a placeholder warning wording revision and batched structural verification. Repeat comparisons on new pages before choosing a default.

### Repeat the protocol

Use a dedicated test CUE_HOME without a running server. Run `python experiment.py review` and `python experiment.py review --page library` for structural controls. With an approved inference service, substitute local for review. With a model operator, substitute worker and follow [the queue protocol](operations.md). Add --solo to remove generated queries and the critic. Keep the same provider, model revision, template and context limit. Repeat runs and record failures, attempts, elapsed times and variance. Each trial creates a new persistent run. The script prints labels and task outputs only when finished. Never give the evaluation script or terminal history to the model.

### Markup, performance and robustness

Run `python eval_markup.py` for original variations inspired by W3C ACT examples for [buttons](https://www.w3.org/WAI/standards-guidelines/act/rules/97a4e1/), [form fields](https://www.w3.org/WAI/standards-guidelines/act/rules/e086e5/) and [links](https://www.w3.org/WAI/standards-guidelines/act/rules/c487ae/). Six failing patterns were flagged and nine other patterns were clear. Two additional warnings concerned CSS-hidden content and placeholder fallback. The tool does not resolve computed styles and deliberately checks persistent labels. This is a hand-selected set of 17 pattern checks, not the official ACT suite.

Run `python benchmark.py`. Five warm structural runs per size on Python 3.12.10 showed medians of 1.89, 12.00 and 48.28 ms at 1, 10 and 40 controls after batching. The previous per-edit implementation measured 564.14 ms at 40. A separate traced run at 40 peaked at 394,336 Python-allocated bytes. These measurements exclude process startup, resident index, SQLite, browser and model memory. Timings will vary.

Run `python -m unittest -v` for validation, persistence, conflict, deadline, approval, authorization and HTTP integration cases. The suite checks a real Git patch against an isolated input. The browser suite and clean-room deployment are separate gates.

## What would falsify the approach?

Use a site-disjoint sample with permission, including multi-language controls, icon-only navigation, malformed fragments and deceptive author strings. Have independent accessibility reviewers assess intended names and rejected proposals without seeing the system choice. Compare time to a sound patch, incorrect approvals, missed names, approval burden, assistive technology outcomes and total inference time across rules, one request and full orchestration. Retain the extra model work only when avoided mistakes justify it.
