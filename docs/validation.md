# Verification guide

Run checks from a fresh checkout with Python 3.12, the [locked runtime](../requirements.lock), Node and Git. The core checks need no network or GPU after installation. Always use fictional markup in test environments.

| Check | What it covers |
|---|---|
| `python verify.py` | Compilation, whitespace, lock alignment, runtime versions, OpenAPI, DOM identifiers and local documentation links |
| `python -m unittest -v` | Source fidelity, injection boundaries, retrieval, actor permissions, concurrency, deadlines, restart, HTTP, CLI and Git |
| `python tutorial.py` | Rebuild the two examples and compare all 30 nonempty patch combinations against the published tutorial |
| `python eval_ranking.py` | Paired structural and offline decisions, including exact phrase overlap |
| `python eval_search.py --ablate` | Lexical, dense and graph contributions, including a typo stress test |
| `python eval_markup.py` | Original examples based on selected W3C patterns |
| `python benchmark.py` | Warm structural checks and Python allocation peaks |

See [retrieval](retrieval.md) for the full experiment including optional CUDA and [evaluation](evaluation.md) for the decision tests. Regenerate public example data only after inspecting intended changes with `python tutorial.py --write`.

## Rendered behavior

Install Playwright in a disposable test environment with the runtime dependencies. Use the following commands on a system with browser libraries installed.

```sh
python -m pip install playwright==1.55.0
python -m playwright install --only-shell chromium firefox
python browser_check.py
python render_check.py
```

The first script starts the real server in a fresh data directory, checks the UI and downloads a patch. It covers Chromium and Firefox at 360 × 780, 768 × 1024, 1366 × 768 and 1920 × 1080. Inspect the captures under screens. The second script applies the actual offline patches to temporary copies, disables page JavaScript, aborts network requests and compares Playwright ARIA snapshots for seven widget names plus the title attribute of one iframe. It renders only the two bundled examples. Never adapt it to render untrusted inputs in a privileged test environment.

Windows test runs passed across these eight browser and viewport pairs. Separate keyboard tests at 320 and 1366 pixels covered selection, confirmation and download. In 32 axe-core 4.10.3 scans across two widths, eight states and both browsers, no violations were reported. Five inconclusive contrast checks were reviewed separately using the CSS colors. These results leave screen readers, physical devices, Safari and user comprehension open. No conformance or remediation guarantee follows.

## Deployment check

With a newly started disposable server and the same CUE_TOKEN in a second shell, run `python smoke.py`. The command submits the fictional library page, polls review, approves the four expected offline choices, downloads and applies the patch to a temporary copy, and leaves the record in History. Pass `--port` for a custom port or `--mode local` for actual model inference. In model mode only matching proposals are approved and at least one match is required. The smoke test checks delivery, not complete model accuracy.

The validation workflow also checks JavaScript syntax, focused Ruff rules, mypy on the CLI, hosted worker and retriever, a dependency advisory scan, a container build, health, smoke and a Git archive integrity check. It runs with read-only repository permissions. The archive stays on the ephemeral runner. Release downloads are separate from these checks.
