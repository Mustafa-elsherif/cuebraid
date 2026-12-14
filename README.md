![Cuebraid — Accessible names, traceable changes](web/social.svg)

# Cuebraid

**Turn missing accessible names in static HTML into reviewable patches.** When a visible label sits beside a form field, the right words may already be on the page. Cuebraid finds those words, shows the relevant guidance and verifies a proposed source change. You choose what to export.

**[Try the interactive guide](https://mustafa-elsherif.github.io/cuebraid/)** · Select changes on two fictional pages, inspect the diff and download a patch. The guide uses precomputed results. Run the local app to review your own files.

![Reviewing an email label in Cuebraid with the proposed insertion highlighted](docs/screens/review.png)

[Source editor](docs/screens/editor.png) · [Mobile review](docs/screens/mobile.png) · [Evaluation](docs/evaluation.md) · [Deployment](docs/operations.md) · [API and CLI](docs/api.md)

## First review

Use Python 3.12 and Git in a private, writable checkout. On Windows, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.lock
.\.venv\Scripts\python.exe server.py
```

On macOS or Linux, substitute `.venv/bin/python` for the Windows interpreter path. Open the private session link printed in your terminal. Keep it secret. The default mode needs no model download, GPU or account.

1. Choose **Use sample**, keep **Structural review** and select **Start review**. The sample has four findings.
2. Select the email field. The proposed insertion adds `for="email"` to the adjacent label. Expand **H44** under **Source guidance** and confirm the label belongs to this field.
3. Inspect the image. Without evidence of its purpose, a reviewer needs to check it in context.
4. Return to the email field and choose **Add to selection**. Review and approve the selection, then download the patch. Approval freezes that run. Reopen it in **History** or delete it when finished.
5. For a real file, use **Load file** to preserve line endings. In a disposable checkout containing the unchanged original, run `git apply --check filename.html.patch` with the actual download name. Inspect the diff, apply it on a branch and test the rendered page with a keyboard and assistive technology.

For a harder exercise, load [library.html](examples/library.html). Its button has both “Go” and “Renew selected loans” as cues. Structural review holds this decision. Repeat with **Offline ranking** and compare the proposed name with the original. The [interactive tutorial source](docs/index.html) uses precomputed results on two fictional pages.

## Choose a decision path

| Mode | What makes the decision | Requirements |
|---|---|---|
| Structural review | Single-cue rules and explicit holds | Locked Python dependencies |
| Offline ranking | A trained classifier compares author wording and abstains on weak or competing cues | Same dependencies |
| Local model | A planner, specialists and critic exchange constrained tool calls | Trusted loopback llama.cpp server and compatible weights |
| External worker | The same tasks through a persistent JSON queue | Trusted operator or optional [Gemini API worker](docs/operations.md#gemini-api-worker) with explicit permission for each run |

All modes retrieve guidance, verify edits and require approval to download a patch. For batch work, `python cue.py submit examples/booking.html examples/library.html --mode ranked` prints one receipt per page. Configure the same owner token for server and CLI first. [Automation, SARIF and source drift checks](docs/api.md)

## How a review works

![Local model workflow, from source through retrieval, specialists, independent review and human approval](docs/system.svg)

The planner generates an evidence search per finding. A trained dual encoder and expanded BM25 index retrieve original summaries of W3C guidance. A graph of elements and applicable techniques reranks the results. Form, action and media specialists can select only exact author cues or hold. A fresh critic sees the proposed edit without the specialist's rationale and can veto it.

For model reviews a separate rule also blocks image descriptions, known generic phrases and competing specific cues. Code constructs the insertion, compares parsed trees and rescans the result. Approval repeats those checks on the exact selection. The CLI compares the current file digest before export. The original stays untouched.

[axe-core](https://github.com/dequelabs/axe-core) covers broader rendered-page testing. [Pa11y CI](https://github.com/pa11y/pa11y-ci) runs checks in a pipeline. Cuebraid focuses on the step after detection, where a maintainer has to justify each source change. Use a browser scanner alongside it.

## Measured on synthetic examples

![Recall at three across six retrieval methods](docs/search.svg)

| Question | Observation |
|---|---|
| Was the preferred source in the first three? | 17/18 for hybrid retrieval, 7/18 for plain BM25. Expanded BM25 with the graph also reached 17/18. |
| Which edits or holds matched the key? | Offline ranking matched 28/30, structural rules 19/30. Excluding cases with exact training phrase overlap, the scores were 18/20 and 17/20. |
| Did additional model calls help? | On two development pages, the local Qwen3 4B workflow matched 11/12 keys with ten calls. Two single calls matched 10/12. A critic endorsed a generic link that the final rule blocked. |
| Did the example changes reach rendered controls? | Seven expected widget names appeared in Playwright ARIA snapshots and one frame received its expected title in each of two browsers. |

The examples are small, synthetic and publicly inspectable. They do not establish customer outcomes, language coverage or conformance. [Decision tests and limitations](docs/evaluation.md) · [Training and ablations](docs/retrieval.md) · [Reproduce checks](docs/validation.md)

## Boundaries

Single owner, trusted workstation, static HTML only. One UTF-8 file per run, up to 100,000 characters, 4,000 elements and 40 findings. A workspace retains up to 60 runs. No crawler, CSS cascade, JavaScript execution, image vision or complete accessible-name computation. False positives and missed issues are possible.

Reviews contain plaintext source. Remove private information before importing. Keep both servers on loopback. Never share a session URL. [Threat model and retention](SECURITY.md)

## Participate

[Contributing](CONTRIBUTING.md) · [Roadmap and changes](CHANGELOG.md) · [Brand](BRAND.md) · [MIT license](LICENSE)

Maintained by Mustafa ElSherif · Mustafa-elsherif
