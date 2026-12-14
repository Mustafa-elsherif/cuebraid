# Evaluation record

All fixtures and training phrases are original and synthetic. There are no customer results, conformance scores or validated productivity gains. An included benchmark should be treated as a regression test once its outcomes guide changes.

## Retrieval

Run `python eval_search.py --details` and see [query splits, training and metrics](retrieval.md). Six configurations use the same 15 guidance cards. The full retriever placed the preferred source in the first three on 17 of 18 transfer queries. The dense and expanded lexical versions each managed 13. Graph constraints matter strongly. There is no evidence here that embeddings alone beat a strong lexical baseline.

## Offline decisions

Run `python eval_ranking.py`. The [30 fictional fragments](../examples/ranking.json) were authored separately from the classifier and frozen before scoring. Each has one finding. Six languages are represented, with 16 expected edits and 14 expected holds. The key records one author's judgment. No independent expert panel adjudicated ambiguous names.

| Method | Correct edits | Correct holds | Wrong edits | Missed edits | Total matches |
|---|---:|---:|---:|---:|---:|
| Structural | 9 | 10 | 4 | 7 | 19/30 |
| Ranked | 14 | 14 | 0 | 2 | 28/30 |

The [ranker](../ranking.py) fits regularized logistic regression from 38 specific and 47 vague phrases using Unicode words, adjacent pairs, length and digit features. A single adjacent label gets priority. Images require manual judgment. Other candidates must clear a zero score threshold and competing text can block an edit. Scores express specificity, not the truth of an action. Unfamiliar wording may be rejected even when useful. The two missed edits were “Train line” and “料金表”.

Ten cases contain at least one exact training phrase after tokenization. Removing those entire cases leaves 18/20 correct for ranking versus 17/20 for rules, with zero and one wrong edits respectively. Most of the full-set advantage disappears. Shared words and topics also remain. Keep this set for regression testing and collect new cases for future comparisons.

## Local inference on development pages

One warm run per condition used Qwen3 4B Q4_K_M, llama.cpp b13171, a single 16,384-token CUDA slot, reasoning disabled, temperature zero and an RTX 4060 Laptop GPU. See [server settings](operations.md#optional-model-server). The timer covers creation through review with Python allocation tracing on. The server was already loaded. Citation membership counts non-search calls, including vetoed proposals. Scores count the final structurally verified choice or hold for each finding.

| Page | Workflow | Requests | Matches | Wrong verified edits | Retrieved IDs | Seconds |
|---|---|---:|---:|---:|---:|---:|
| Booking | One call | 1 | 5/6 | 0 | 6/6 | 3.453 |
| Booking | Planner, specialists and critic | 5 | 5/6 | 0 | 9/9 | 9.187 |
| Library | One call | 1 | 5/6 | 0 | 6/6 | 3.765 |
| Library | Planner, specialists and critic | 5 | 6/6 | 0 | 11/11 | 10.250 |

The extra roles recovered the renewal action on Library. On Booking they recovered the close button but missed the workshop link. A critic endorsed “Click here” and incorrectly described placeholder text as persistent. The final rule withheld that link. Citation membership measures the source of the ID only. Treat explanations as claims to check.

Earlier development runs exposed malformed responses and an erroneous image proposal. The revised local schema binds each array position to its own finding, citations and choices. A separate rule blocks images, known vague phrases and competing specific names on both model paths. These pages informed those changes. The small difference between workflows on familiar examples does not establish generalization. In a separate recovery exercise, missing authorization and deliberately invalid model output exhausted the allowed attempts. A retry with corrected settings preserved the job. An approved patch applied to a copy and remained identical after restart.

## Gemini API transport

On the fictional Library page, the hosted worker accepted real planner, form and action responses from Gemma 4 31B. Four requests returned HTTP 503 across seven dispatches, including a media request to Gemma 4 26B. Explicit recovery retained completed tasks. The run reached the retry limit before criticism and review. No complete hosted score or availability guarantee follows. Offline and local modes are independent of that service. The [worker procedure](operations.md#gemini-api-worker) requires explicit upload permission.

## Earlier supervised worker trials

Two pages each require four author-supported names and two holds. Exact agreement counts both edits and holds. Wrong proposals include changes where a hold was expected. A model choice must still pass the structural gate to count. Expected labels were specified before worker submissions and withheld from inference contexts.

| Page | Path | Model requests | Decisions matching key | Wrong proposals |
|---|---|---:|---:|---:|
| Booking | Rules | 0 | 5/6 | 0 |
| Booking | One model request | 1 | 6/6 | 0 |
| Booking | Planner, specialists and critic | 5 | 6/6 | 0 |
| Library | Rules before generic phrase fix | 0 | 4/6 | 1 |
| Library | Rules after fix | 0 | 5/6 | 0 |
| Library | Planner, specialists and critic | 5 | 6/6 | 0 |

The external worker path used live language model responses delivered by a supervising operator via standard input. The workers were given the queued requests without source code or the answer key. New contexts separated planning, specialist work and criticism. A single context handled the three specialist packets within each trial. The execution environment did not pin the serving model revision, sampling or token usage. No answers are embedded in the application. These earlier trials used neither the local llama.cpp server nor the Gemini API worker.

Each multi-role run accepted five task responses in five submissions. Across them, 20 of 20 specialist and critic calls cited an ID actually retrieved for that finding. This measures citation membership, not whether an expert would agree with each interpretation. The library trial took 117.34 seconds from API receipt to review including operator scheduling and polling. Four selected changes passed a separate Git apply check on a copy, including an Arabic control name. The booking trial used separate scheduler invocations. Re-reading a saved run is not an inference latency measurement.

The extra roles did not improve the clean booking score over a single call. In a separate controlled fault test we injected a technically admissible but generic “Click here” link proposal. Structural checks alone allowed it. An isolated model critic vetoed it with a destination-specific explanation. This demonstrates a possible recovery, not an estimated success rate. The rules path now withholds a small English set of generic cues after the library regression. The earlier booking run also preceded a placeholder warning wording revision and batched structural verification. Repeat comparisons on new pages before choosing a default.

### Repeat the protocol

Use a dedicated test CUE_HOME without a running server. Run `python experiment.py review` and `python experiment.py review --page library` for structural controls. With an approved inference service, substitute local for review. With a model operator, substitute worker and follow [the queue protocol](operations.md). Add --solo to remove generated queries and the critic. Keep the same provider, model revision, template and context limit. Repeat runs and record failures, attempts, elapsed times and variance. Each trial creates a new persistent run. The script prints labels and task outputs only when finished. Never give the evaluation script or terminal history to the model.

### Markup, performance and robustness

Run `python eval_markup.py` for original variations inspired by W3C ACT examples for [buttons](https://www.w3.org/WAI/standards-guidelines/act/rules/97a4e1/), [form fields](https://www.w3.org/WAI/standards-guidelines/act/rules/e086e5/) and [links](https://www.w3.org/WAI/standards-guidelines/act/rules/c487ae/). Six failing patterns were flagged and nine other patterns were clear. Two additional warnings concerned CSS-hidden content and placeholder fallback. The tool does not resolve computed styles and deliberately checks persistent labels. This is a hand-selected set of 17 pattern checks, not the official ACT suite.

Run `python benchmark.py`. Five warm structural runs per size on Python 3.12.10 showed medians of 2.47, 15.41 and 57.26 ms at 1, 10 and 40 controls. A separate traced run at 40 peaked at 452,945 Python-allocated bytes. These measurements exclude process startup, resident index, SQLite, browser and model memory. Timings will vary.

Run `python -m unittest -v` for validation, persistence, conflict, deadline, approval, authorization and HTTP integration cases. The suite checks a real Git patch against an isolated input. The browser suite and clean-room deployment are separate gates.

## What would falsify the approach?

Use a site-disjoint sample with permission, including multi-language controls, icon-only navigation, malformed fragments and deceptive author strings. Have independent accessibility reviewers assess intended names and rejected proposals without seeing the system choice. Compare time to a sound patch, incorrect approvals, missed names, approval burden, assistive technology outcomes and total inference time across rules, one request and full orchestration. Retain the extra model work only when avoided mistakes justify it.
