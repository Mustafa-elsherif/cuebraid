# API v1

Listen on 127.0.0.1:8877. All routes below except GET /health are relative to /api/v1 and require Authorization Bearer with the owner token. Use application/json for POST, including an empty object for commands. GET /openapi.json provides machine-readable input and response schemas.

| Operation | Meaning |
|---|---|
| GET /health on server root | Worker thread and SQLite readiness, independent of model availability |
| GET /runs | Newest first summaries and configured local model availability |
| POST /runs | Send name, html and mode (review, ranked, local or worker). Returns 202 and a run with id |
| GET /runs/{id} | Current stage, status, SHA-256, evidence, decisions, events and diff |
| POST /runs/{id}/cancel | Cancel active work and invalidate stale writes |
| POST /runs/{id}/retry | Resume a failed or cancelled snapshot up to three times |
| POST /runs/{id}/approve | Send {"ids":["F1"]} with a unique nonempty subset of verified proposals |
| GET /runs/{id}/patch | Approved unified diff as UTF-8 text |
| DELETE /runs/{id} | Delete a terminal run |

Poll every two seconds until review, failed, cancelled or approved. Waiting means the operator must service inference requests. Authorized owners can inspect the preview diff before approval. Missing or wrong token returns 401, origin or host mismatch 403, stale state or invalid transition 409, size 413, media type 415 and schema or verification error 422.

For retries, supply the optional Idempotency-Key request header with 16–96 ASCII letters, digits, hyphens or underscores. Use a fresh random value per submission. Repeating it with identical inputs returns the existing run at its current stage. A different input under the same key returns 409. Only a digest of the key is stored. Deleting a review removes the mapping. Without this header each request creates a new run, so check History before resubmitting.

## Batch intake and source integrity

In a shell with the same CUE_TOKEN as the server run

```sh
python cue.py submit examples/booking.html examples/library.html
```

The command prints one JSON receipt per file. It defaults to structural review. Supply --mode ranked for offline classification or --mode local or --mode worker for model tasks. A batch stops on first error and earlier receipts remain valid. Use up to 20 regular files with distinct base names. Names must begin with an ASCII alphanumeric, underscore or hyphen, contain only those characters and dots, end with .html and fit 75 characters.

Substitute the receipt identifier for RUN_ID. After review, export the findings with `python cue.py sarif RUN_ID examples/library.html report.sarif`. After approval export with `python cue.py patch RUN_ID examples/library.html library.patch`. Existing outputs are never overwritten. Both commands compare the exact input digest. Files use base names only. Run Git checks from a disposable worktree containing the matching file at its root. Keep SARIF reports with their corresponding source revision. They describe the original page, including findings with approved changes.

## Tool contract

A reply is one JSON object with a calls array of 1–6 objects. Each has id, tool, argument, cite and reason strings. One call per assigned finding is mandatory. The planner may call lookup with a query and no citation. Specialists may call propose with an exact available choice or hold with an empty argument. Critics may endorse or veto with an empty argument. All except lookup must cite a retrieved ID. Reasons are short public justifications. Unknown fields, invented choices, extra IDs and permission mismatches fail validation. No role can use approval, network, code execution or file tools.

The shared snapshot contains evidence and proposed changes. Isolated messages contain only the assigned findings. The critic sees the change without the specialist's rationale. Each task stores its attempt count, result and application state. Memory is run-local. No learning across customer files occurs.
