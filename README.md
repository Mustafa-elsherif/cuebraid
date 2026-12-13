![Cuebraid — Accessible names, traceable changes](web/social.svg)

# Cuebraid

**Turn missing accessible names in static HTML into reviewable patches.** Cuebraid looks for text an author has already supplied, retrieves relevant W3C guidance and stages changes that a reviewer can inspect line by line. It never edits the submitted file.

An agency maintaining many small sites can start with one page, review the evidence, download a unified diff and attach the original findings to an engineering ticket as SARIF.

**Development build 0.2.0-dev** · Single-owner local workspace. Browser acceptance, local model serving, hosted CI and container execution remain unverified. No conformance claim.

## First review

Use Python 3.12 and Git. On Windows, in a private writable checkout, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

On macOS or Linux use `.venv/bin/python` in place of the Windows interpreter path. If the listed versions are already installed, run `python verify.py` and `python server.py` directly. Open the private session URL printed in an interactive terminal. Do not share that URL. For scripted use see [deployment](docs/operations.md).

1. Choose **Use sample** and **Structural review**. Start the review. Four findings should appear.
2. Open the email field and compare its source with the visible label. Expand **Source guidance**. Selecting the proposed change connects the label to the existing input ID.
3. Inspect the image. Without evidence of its purpose, a reviewer should look at the image in context. No guessed description is offered.
4. Choose **Add to selection**, review the selection and approve it. Download the patch. Approval freezes this run. History retains it until deletion.
5. For a real file, keep an unchanged copy and run `git apply --check filename.html.patch` in the directory containing the original file, substituting the downloaded name. Inspect the diff and test the rendered result with keyboard and assistive technology before merging.

For a harder exercise, load [library.html](examples/library.html). Both “Go” and “Renew selected loans” are available on the same button. Structural review declines to choose. A language model can compare the two and send a proposed name to a separate critic.

## What runs where

| Mode | Decision path | Requirement |
|---|---|---|
| Structural review | Static checks, retrieved guidance, conservative single-cue rules | Python dependencies only, no LLM |
| Local model | Planner, specialist tasks and critic via loopback chat completions | Trusted llama.cpp server and compatible weights, unverified here |
| External worker | Same tasks exchanged through a durable JSON queue | An operator or integration must supply inference, no model bundled |

[Model setup and worker contract](docs/operations.md) · [REST and CLI](docs/api.md) · [Security](SECURITY.md)

## How a review works

![Workflow and retrieval](docs/system.svg)

The planner creates one evidence search per finding. A contrastive encoder and two lexical indexes support retrieval. Rank fusion and an applicability graph select guidance. Form, action and media specialists can propose only an existing source cue or hold. A separate reviewer can veto. The model has no free-form patch tool. Source insertion, independent tree comparison and rescanning happen in application code. A person selects changes before export.

[axe-core](https://github.com/dequelabs/axe-core) offers broader rendered-page testing. [Pa11y CI](https://github.com/pa11y/pa11y-ci) runs accessibility checks in a pipeline. Cuebraid focuses on a smaller step after detection. It ties constrained source edits to specific author cues, keeps model decisions inspectable and makes the approved subset independently checkable. Use a browser scanner alongside it.

## Evaluation

![Synthetic search evaluation](docs/search.svg)

On 18 synthetic transfer queries the preferred source appeared among the top three for 17 with the full retriever and 7 with plain BM25. On two synthetic pages, external LLM workers matched all 12 expected decisions, including four holds. The single-call baseline also matched all six on the one page where it was tested. This sample does not establish an accuracy advantage. [Methods, failure cases and costs](docs/evaluation.md) · [Training and retrieval](docs/retrieval.md).

## Boundaries

Static HTML only, one file per run, UTF-8, 100,000 characters, 40 findings, 4,000 elements, 60 retained runs. No URL crawler, browser execution, CSS cascade, full accessible-name computation or image vision. Source text can be misleading. Missing issues and false warnings are possible. The workspace stores source and model responses unencrypted.

## Participate

[Contributing](CONTRIBUTING.md) · [Roadmap and changes](CHANGELOG.md) · [Brand](BRAND.md) · [MIT](LICENSE)

Maintained by Mustafa ElSherif · Mustafa-elsherif
