# Deployment and inference

## One trusted workstation

Use Python 3.12 and install the [locked runtime](../README.md#first-review) in a fresh virtual environment. The Windows checks used Python 3.12.10. No JavaScript build is needed. Git is used for patch checks. Use an unsynced directory with owner-only permissions and one server per state directory.

Interactive startup generates a session token and prints the private URL to your terminal. The fragment is removed by the UI, and the token is retained in session storage. Stop with Ctrl+C. Restarting without CUE_TOKEN generates another token. The same database remains. A local user with the data directory already has access to all files.

For CLI automation, run this in PowerShell with the virtual environment active. The second window inherits the same token. Use it for CLI commands while the original window runs the server. Close both when done.

```powershell
$env:CUE_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
Start-Process powershell.exe -ArgumentList '-NoProfile','-NoExit'
python server.py
```

When setting a token explicitly, open http://127.0.0.1:8877/ and use that token. The server does not print it. CUE_HOME defaults to .state beside server.py. CUE_MODEL defaults to cue-local. Use --port for an alternate port. Local startup reads process variables directly. Only Compose reads .env automatically.

## Optional model server

The local adapter expects a trusted [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) on 127.0.0.1 port 19880. Check its identity and logging policy before sending source. CUE_MODEL_PORT accepts ports 1024 through 65535. The alias in /v1/models must match CUE_MODEL. Requests use /v1/chat/completions with temperature zero, a task-specific JSON schema, a 1,500-token output cap and a 90-second socket timeout. The adapter rejects oversized responses and follows no redirects. Each task gets two attempts per execution. The overall budget is 80 attempted calls across retries.

The reference configuration uses [Qwen3 4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF) Q4_K_M revision `bc640142c66e1fdd12af0bd68f40445458f3869b` under Apache-2.0 and [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171). Obtain them separately. Check the model SHA-256 against `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. Keep a separate random model token in a private file outside the checkout. The token must differ from the application owner token. Substitute actual paths for both files.

```sh
llama-server -m /models/Qwen3-4B-Q4_K_M.gguf --alias cue-local --host 127.0.0.1 --port 19880 --api-key-file /private/model.key --offline --no-ui --no-slots --no-agent --no-cache-prompt --cache-ram 0 --reasoning off -ngl 99 -c 16384 -np 1
```

Set CUE_MODEL_TOKEN in the application process to the contents of the model key file without a trailing newline. Model presence is checked on history reads. It is not proof that the service accepts authenticated generation requests. Select Local model only after checking both servers. Automatic selection is opt-in under Settings. A failed model run never switches silently to rules. If memory is tight, use Offline ranking.

## Asynchronous worker transport

Select External worker. While waiting, the app shows the run ID. An operator with trusted filesystem access runs `python worker.py RUN_ID` in the same environment. The output maps task IDs to individual system/user message arrays. Give each array to an isolated inference context with **no tools**. Pass only its JSON response to the trusted operator. Never let a model access the operator's filesystem or shell. Submit each response on standard input to `python worker.py RUN_ID TASK_ID`. Use UTF-8. For example, a Python integration can pass `input=json.dumps(reply).encode()` to subprocess.run with an argument list and check=True. The application validates and executes allowed calls. Fetch the next wave until the state is review, failed or cancelled.

The standalone experiment has no server scheduler. Use `python experiment.py resume --run RUN_ID` after every wave, with the same --page option. For API-created runs leave progression to the server. One operator should serialize submissions. On conflict refresh tasks before retrying. Pending jobs expire after one hour in worker mode, 15 minutes otherwise. A generation in progress may finish after cancellation. Optimistic writes discard its late result.

## Gemini API worker

This optional native worker uses Gemma 4 31B through the Gemini API. It has no provider tools. Only use public or fictional data approved for transmission to Google. Check [pricing](https://ai.google.dev/gemini-api/docs/pricing#gemma-4), [limits](https://ai.google.dev/gemini-api/docs/rate-limits) and [data terms](https://ai.google.dev/gemini-api/terms) for your project first. The client cannot determine your billing tier. For zero-cost use, require a free project and a free model. If uncertain, stay offline.

1. Choose **External worker** and start one review. Check the run ID and the source before authorizing transmission. No upload occurs from the browser.
2. In a separate trusted terminal with the same CUE_HOME and Python environment, supply GEMINI_API_KEY through a secret manager. Keep the key out of the server, shell history and .env. Run `python gemini_worker.py --allow-upload RUN_ID` after replacing RUN_ID. This sends the assigned snippets and evidence for up to five tasks. Inspect the results in the local application. Model explanations can be wrong even when a citation is valid.
3. The worker waits 13 seconds between requests and stops on a provider error or invalid reply. Each call has a 60-second socket timeout, a 1,500-token output limit and a 64 KiB response limit. No fallback model or automatic retry is used. Exit 2 can mean more tasks remain. Check History before authorizing another batch. Use `--limit 1` to send a single packet.

To explicitly choose the smaller Gemma 4 model, add `--model gemma-4-26b-a4b-it`. Each dispatch records the model before sending. Respect project quotas across both models. If interrupted, confirm the old worker has stopped. Cancel a stuck run and use Retry to release a pending claim. For a failed run, use Retry directly once service limits permit. Completed tasks remain stored. A new attempt may resend an interrupted request. Never run two operators for the same review. In an isolated experiment with no server, use `python experiment.py worker --page library` and append `--standalone` to the worker command. Score the completed run with `python experiment.py resume --page library --run RUN_ID`.

## Container deployment

Set CUE_TOKEN as above. Run `docker compose config --quiet`, then `docker compose up --build`. The manifest publishes only 127.0.0.1:8877 and uses a named volume. Do not launch --container outside that private mapping. Offline ranking and structural review need no sidecar. For operator mode use `docker compose exec -T studio python worker.py RUN_ID` and the same command with the task ID for submission. Container loopback cannot reach a model running on host loopback. Prefer native deployment for local model mode. Stop with `docker compose down`. This leaves the volume intact. See the [deployment check](validation.md#deployment-check).

## Recovery

If a review stalls, use /health, History and Activity. Cancel before retrying. Check the expected model alias, filesystem space and permissions. After a crash restart a single server against the same CUE_HOME. Jobs reload from SQLite at their last committed transition. Back up the entire state directory with the service stopped before upgrading. Schema version 1 is created automatically. A newer unknown version refuses startup. Restore a complete known-good backup on corruption. Never publish the state directory or expose this single-user service to a network.
