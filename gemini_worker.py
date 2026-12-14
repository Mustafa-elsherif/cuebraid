"""Explicit, single-run Gemini API transport. Never imported by the web service."""
import argparse
import http.client
import json
import os
import sys
import time

import agents
import jobs

MODELS = ("gemma-4-31b-it", "gemma-4-26b-a4b-it")


class Unavailable(Exception):
    pass


def generate(task, key, model):
    if model not in MODELS:
        raise ValueError("Unsupported model.")
    system, user = task["messages"]
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": system["content"]}]},
        "contents": [{"role": "user", "parts": [{"text": user["content"]}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 1500},
    }).encode()
    if len(body) > 65536:
        raise ValueError("Packet too large.")
    conn = http.client.HTTPSConnection("generativelanguage.googleapis.com", timeout=60)
    try:
        conn.request("POST", f"/v1beta/models/{model}:generateContent", body,
                     {"Content-Type": "application/json", "x-goog-api-key": key})
        response = conn.getresponse()
        if response.status != 200:
            raise Unavailable(f"Provider returned HTTP {response.status}.")
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("Response too large.")
        result = json.loads(raw)
    finally:
        conn.close()
    candidate, = result["candidates"]
    if candidate["finishReason"] != "STOP":
        raise ValueError("Incomplete response.")
    part, = [p for p in candidate["content"]["parts"] if not p.get("thought")]
    text = part["text"].strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    return json.loads(text)


def dispatch(run, key, model=MODELS[0]):
    """Persist before sending. A crash requires an explicit cancel and retry."""
    if (run["mode"] != "worker" or run["status"] != "waiting"
            or time.time() >= run["deadline"] or run["calls"] >= 80):
        raise jobs.Conflict("Run unavailable.")
    task_id, task = next(iter(jobs.pending(run).items()))
    if task.get("dispatched") or task["attempts"] >= 3:
        raise jobs.Conflict("Already claimed.")
    task["dispatched"] = True
    task["attempts"] += 1
    run["calls"] += 1
    agents.event(run, task["role"], "inference", model + " · " + task_id)
    jobs.save(run)
    try:
        reply = generate(task, key, model)
        result = agents.validate(run, task, reply)
        if time.time() >= run["deadline"]:
            raise ValueError("Deadline reached.")
    except Exception as error:
        detail = str(error) if isinstance(error, Unavailable) else "No valid response."
        run.update(status="failed", error=detail + " Check provider limits before retrying.")
        agents.event(run, task["role"], "rejected", detail)
        jobs.save(run)
        raise Unavailable(run["error"]) from None
    task["result"] = result
    agents.event(run, task["role"], "received", task_id)
    if not jobs.pending(run):
        run["status"] = "queued"
    jobs.save(run)


def process(rid, key, limit, standalone, model=MODELS[0]):
    sent = 0
    next_send = 0.0
    end = time.monotonic() + 600
    while time.monotonic() < end:
        run = jobs.read(rid)
        if run["mode"] != "worker":
            raise jobs.Conflict("Expected worker mode.")
        if run["status"] in ("queued", "running"):
            if standalone:
                jobs.tick(rid)
            else:
                time.sleep(.5)
        elif run["status"] != "waiting" or sent >= limit:
            return run["status"], sent
        elif time.monotonic() < next_send:
            time.sleep(min(1, next_send - time.monotonic()))
        else:
            dispatch(run, key, model)
            sent += 1
            next_send = time.monotonic() + 13
    raise Unavailable("Worker time budget reached.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-upload", required=True, metavar="RUN_ID",
                        help="Authorize sending this run's snippets and evidence to Google.")
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--standalone", action="store_true",
                        help="Advance an experiment with no active web server.")
    args = parser.parse_args()
    key = os.environ.pop("GEMINI_API_KEY", "")
    if not key:
        parser.error("Set GEMINI_API_KEY in the worker process.")
    jobs.migrate()
    status, sent = process(args.allow_upload, key, args.limit, args.standalone, args.model)
    print(args.model, status, "accepted requests", sent)
    return 0 if status == "review" else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Unavailable as error:
        sys.exit(str(error))
    except (jobs.Conflict, KeyError):
        sys.exit("Check the run, its deadline and any pending worker in History.")
