# 0.3.0

First public version for single-owner, local review.

- Compare existing author cues using an offline classifier, or request a scoped planner, form, action and media specialists, and an independent critic.
- Retrieve guidance through lexical and learned indexes, rank fusion and an applicability graph. Reproduce the evaluation and optional GPU comparison.
- Keep model work in a separate queue, resume SQLite snapshots and deduplicate API submissions with an optional request key.
- Inspect findings, source evidence, highlighted changes and activity on desktop or mobile. Approve a subset, export patches and attach SARIF to a review.
- Recompute allowable insertions before export. Withhold changes for ambiguous label relationships, duplicate IDs and unsupported markup.
- Exercise both bundled examples with real Git patches and before-and-after browser checks.
- Run a bounded Gemini API worker with explicit per-run upload permission. Local inference uses a separate schema for each finding. A final rule can block an endorsed change.

## Upgrade from development builds

Stop the application and back up the whole data directory. The database remains at schema version 1. Rescan older pending reviews if stronger checks reject their stored proposals. The default local model port is now 19880. Use CUE_MODEL_PORT to specify a different trusted loopback port.

## Next investigations

1. Compare time to a sound fix and incorrect approvals on consented, site-disjoint pages with independent reviewers.
2. Check screen readers and additional browser engines. Document the role of computed styles and placeholder fallback.
3. Evaluate broader languages and misleading cues on fresh holdouts before expanding automation.
