# Deployment and inference

## One trusted workstation

Use Python 3.12.10. Install requirements in a fresh virtual environment. The runtime pins are from the development machine. A clean download was not verified. No JavaScript build is needed. Git is used for patch checks. Use an unsynced directory with owner-only permissions and one server per state directory.

Interactive startup generates a session token and prints the private URL to your terminal. The fragment is removed by the UI, and the token is retained in session storage. Stop with Ctrl+C. Restarting without CUE_TOKEN generates another token. The same database remains. A local user with the data directory already has access to all files.

For CLI automation, run this in PowerShell without logging the secret. Keep the same environment for the CLI.

```powershell
$env:CUE_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
python server.py
```

When setting a token explicitly, open http://127.0.0.1:8877/ and use that token. The server does not print it. CUE_HOME defaults to .state beside server.py. CUE_MODEL defaults to cue-local. Use --port for an alternate port. Local startup reads process variables directly. Only Compose reads .env automatically.

## Optional model server

The local adapter expects a trusted [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) on 127.0.0.1 port 8080. Check its identity and logging policy before sending source. The alias in /v1/models must match CUE_MODEL. Requests use /v1/chat/completions with temperature zero, JSON object format and a 1,500-token output cap. Support for chat templates, structured output and context length varies by model.

An unverified starting configuration is [Qwen2.5 7B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF) at Q4_K_M with both shards together. Obtain approved weights and verify their license and integrity separately. No weights are included. Example for a compatible installed runtime, after substituting the path, is

```sh
llama-server -m /models/first-shard.gguf --alias cue-local --host 127.0.0.1 --port 8080 -c 16384
```

Check memory use before GPU offload. Start with short pages. Reduce model size if memory is tight. If Settings cannot find the alias, check the server and try again. A failed model run never switches silently to rules. Local inference has not been benchmarked on the target GPU.

## Asynchronous worker transport

Select External worker. While waiting, the app shows the run ID. An operator with trusted filesystem access runs `python worker.py RUN_ID` in the same environment. The output maps task IDs to individual system/user message arrays. Give each array to an isolated inference context with **no tools**. Pass only its JSON response to the trusted operator. Never let a model access the operator's filesystem or shell. Submit each response on standard input to `python worker.py RUN_ID TASK_ID`. Use UTF-8. For example, a Python integration can pass `input=json.dumps(reply).encode()` to subprocess.run with an argument list and check=True. The application validates and executes allowed calls. Fetch the next wave until the state is review, failed or cancelled.

The standalone experiment has no server scheduler. Use `python experiment.py resume --run RUN_ID` after every wave, with the same --page option. For API-created runs leave progression to the server. One operator should serialize submissions. On conflict refresh tasks before retrying. Pending jobs expire after one hour in worker mode, 15 minutes otherwise. A generation in progress may finish after cancellation. Optimistic writes discard its late result.

## Container candidate

Set CUE_TOKEN as above. Run `docker compose config --quiet`, then `docker compose up --build`. The manifest publishes only 127.0.0.1:8877 and uses a named volume. Do not launch --container outside that private mapping. Structural review needs no sidecar. For operator mode use `docker compose exec -T studio python worker.py RUN_ID` and the same command with the task ID for submission. Container loopback cannot reach a model running on host loopback. Prefer native deployment for local model mode. Stop with `docker compose down`. This leaves the volume intact. Container startup is unverified.

## Recovery

If a review stalls, use /health, History and Activity. Cancel before retrying. Check the expected model alias, filesystem space and permissions. After a crash restart a single server against the same CUE_HOME. Jobs reload from SQLite at their last committed transition. Back up the entire state directory with the service stopped before upgrading. Schema version 1 is created automatically. A newer unknown version refuses startup. Restore a complete known-good backup on corruption. Never publish the state directory or expose this single-user service to a network.
