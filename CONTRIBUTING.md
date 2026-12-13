# Contributing

Use a separate checkout with Python 3.12, Node and Git. Install requirements and run the following from its root.

```sh
python verify.py
python -m unittest -v
python eval_search.py --details
python eval_markup.py
python benchmark.py
node --check web/app.js
```

For optional browser testing, install Playwright 1.55.0 in a test environment with Chromium and Firefox. Run `python browser_check.py`. It starts an isolated server, uses the synthetic sample, checks layout width and downloads a patch. Inspect all eight screenshots manually. Verify keyboard focus, zoom, screen reader labels, long lines, validation and the empty states before accepting visual changes.

Submit a minimal synthetic reproduction. State what someone should hear, why the change is supported by the source and when it should abstain. Include negative cases, parser differences and any effects on consent, memory or latency. Keep training data separate from holdouts. Ship original summaries with primary-source links. Follow the [conduct policy](CODE_OF_CONDUCT.md).
