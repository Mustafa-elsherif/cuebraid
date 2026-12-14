# Security boundaries

Use a single owner on a trusted workstation. Never expose the API or model server to a shared network. The bearer token has full workspace authority. There is no tenant isolation. Keep tokens out of shared terminals, browser history exports, shell arguments, screenshots and source control. A session URL is a credential. Disconnect clears only this tab's saved token. Restart with a different token to rotate it.

| Risk | Control and residual risk |
|---|---|
| Untrusted input | No crawling or rendering submitted HTML. Text nodes, fixed assets, self-only CSP, origin and host checks. Source and diffs can still be harmful if opened as active pages. |
| Untrusted model | Tool calls validated by role, assigned IDs, citation membership and exact allowable text. Neither prompts nor responses execute commands. Misleading cues or prompt injection may still affect selection or explanations. |
| Unexpected changes | Attribute insertions only, escaped values, second tree check, re-scan, approval and CLI digest comparison. Parsers cannot establish runtime behavior or accessible meaning. Test the diff on a branch. |
| Data exposure | SQLite, model prompts, responses, WAL, exports and backups are plaintext. File context may contain private values or URLs. Strip secrets before import. Verify that the configured model process is trustworthy. Checking an alias cannot authenticate the process. |
| Resource pressure | File, node, run and request limits, separate serial queues for local model and other reviews, task batches and finite retries. A blocking model call can delay other model jobs. An adversarial local process can exhaust the service. |
| Worker trust | Keep the operator separate from the model. The CLI has direct database access as the local user. Only send a scoped request to an approved model. The model should have no other tools. |

Only source supplied by the owner is analyzed. Guidance is bundled, with optional links to W3C. No analytics, prompt logging service, remote model account or automated publishing is required. Avoid hosted inference unless your organization has approved it.

The [optional Gemini API worker](docs/operations.md#gemini-api-worker) sends snippets, author cues, guidance and proposed changes to Google for the explicitly selected run. A snippet can contain URLs, form values or credentials. Use only public or fictional examples cleared for that service. Provider processing, retention and possible use for product improvement are separate from local deletion. Use a restricted key in the dedicated worker process only. The worker sends it in a header to a fixed HTTPS endpoint, rejects redirects and never prints provider error bodies. Never paste a provider key into the application or pass it on a command line.

Cancel running work before deleting a review in History. Deletion removes its record. SQLite pages and backups can retain data. To reset all local data, stop the service and remove only the dedicated CUE_HOME directory after confirming its location and keeping any required secure backup. Delete exports separately. Container storage uses the reviews volume. None of these actions guarantees forensic erasure.

Report issues privately through repository security reporting if enabled. Otherwise request a private channel from the owner. Use fictional data and do not attach tokens, real HTML, raw prompts or state files.

## Dependency review

Install the runtime from requirements.lock using wheel-only, hash-checked pip. The release checks compare these pins to requirements.txt and query published advisories. An advisory scan cannot rule out undisclosed defects. Review the upstream release and new hashes on every update. Only project source, examples and documentation are in the release archive. No model, native libraries, framework distributions or W3C documents are bundled. Preserve all applicable notices, including native library licenses, if redistributing an image.
