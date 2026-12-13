# Security boundaries

This development build is intended for a single owner on a trusted workstation. Never expose the API or model server to a shared network. The bearer token has full workspace authority. There is no tenant isolation. Keep tokens out of shared terminals, browser history exports, shell arguments, screenshots and source control. A session URL is a credential. Disconnect clears this tab's saved token, not other sessions. Restart with a different token to rotate it.

| Risk | Control and residual risk |
|---|---|
| Untrusted input | No crawling or rendering submitted HTML. Text nodes, fixed assets, self-only CSP, origin and host checks. Source and diffs can still be harmful if opened as active pages. |
| Untrusted model | Tool calls validated by role, assigned IDs, citation membership and exact allowable text. Neither prompts nor responses execute commands. Misleading cues or prompt injection may still affect selection or explanations. |
| Unexpected changes | Attribute insertions only, escaped values, second tree check, re-scan, approval and CLI digest comparison. Parsers cannot establish runtime behavior or accessible meaning. Test the diff on a branch. |
| Data exposure | SQLite, model prompts, responses, WAL, exports and backups are plaintext. File context may contain private values or URLs. Strip secrets before import. Verify that the configured model process is trustworthy. Checking an alias cannot authenticate the process. |
| Resource pressure | File, node, run and request limits, serial scheduler, task batches and finite retries. This is not hardened against hostile local processes. Time limits are checked between transitions. A blocking call can delay other jobs. |
| Worker trust | Keep the operator separate from the model. The CLI has direct database access as the local user. Only send a scoped request to an approved model. The model should have no other tools. |

Only source supplied by the owner is analyzed. Guidance is bundled, with optional links to W3C. No analytics, prompt logging service, remote model account or automated publishing is required. Avoid hosted inference unless your organization has approved it.

Cancel running work before deleting a review in History. Deletion removes its record. SQLite pages and backups can retain data. To reset all local data, stop the service and remove only the dedicated CUE_HOME directory after confirming its location and keeping any required secure backup. Delete exports separately. Container storage uses the reviews volume. None of these actions guarantees forensic erasure.

Report issues privately through repository security reporting if enabled. Otherwise request a private channel from the owner. Use fictional data and do not attach tokens, real HTML, raw prompts or state files.
