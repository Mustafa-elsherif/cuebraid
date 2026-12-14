# Contributing

Use a separate checkout with Python 3.12, Node and Git. Install requirements and run the following from its root.

```sh
python verify.py
python -m unittest -v
python eval_search.py --details
python eval_markup.py
python eval_ranking.py
python tutorial.py
python benchmark.py
node --check web/app.js
node --check docs/tutorial.js
```

Follow the [verification guide](docs/validation.md) for browser testing and Git patch checks. Inspect the screenshots manually. Verify keyboard focus, zoom, screen reader labels, long lines, validation and the empty states before accepting visual changes. When changing dependencies, update both the runtime pins and SHA-256 wheel hashes from the relevant PyPI release files. Verify a fresh install and repeat the advisory scan.

Submit a minimal synthetic reproduction. State what someone should hear, why the change is supported by the source and when it should abstain. Include negative cases, parser differences and any effects on consent, memory or latency. Keep training data separate from holdouts. Ship original summaries with primary-source links. Follow the [conduct policy](CODE_OF_CONDUCT.md).
