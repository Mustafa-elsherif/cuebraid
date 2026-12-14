"""SQLite snapshot scheduler with optimistic commits and bounded inference."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time

from agents import advance, eligible, event, infer, now, validate
from markup import patch

BASE = Path(os.environ.get("CUE_HOME", Path(__file__).parent / ".state"))
ACTIVE = ("queued", "running", "waiting")


class Conflict(Exception):
    pass


@contextmanager
def database():
    BASE.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(BASE / "runs.sqlite", timeout=8)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def migrate():
    with database() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise RuntimeError("Newer database version. Use a compatible application.")
        if not version:
            db.execute("CREATE TABLE runs(id TEXT PRIMARY KEY,status TEXT,rev INTEGER,body TEXT)")
            db.execute("CREATE INDEX queue ON runs(status)")
            db.execute("PRAGMA user_version=1")


def create(name: str, html: str, mode: str, solo=False, request_key=None):
    run = dict(id=secrets.token_hex(12), name=name, created=now(), status="queued",
               mode=mode, html=html, stage="intake", rev=0, events=[], tasks={}, approved=[],
               diff="", findings=[], error="", solo=solo, retries=0, calls=0,
               deadline=time.time() + (3600 if mode == "worker" else 900))
    event(run, "queue", "created", name)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if request_key is not None:
            digest = hashlib.sha256(request_key.encode()).hexdigest()
            row = db.execute("SELECT body FROM runs WHERE json_extract(body, '$.request_key')=?",
                             (digest,)).fetchone()
            if row:
                previous = json.loads(row[0])
                if any(previous[k] != run[k] for k in ("name", "html", "mode", "solo")):
                    raise Conflict("This request key belongs to a different review.")
                return previous
            run["request_key"] = digest
        if db.execute("SELECT count(*) FROM runs").fetchone()[0] >= 60:
            raise Conflict("Remove old runs before adding another.")
        db.execute("INSERT INTO runs VALUES(?,?,0,?)", (run["id"], "queued", json.dumps(run)))
    return run


def read(rid):
    with database() as db:
        row = db.execute("SELECT body FROM runs WHERE id=?", (rid,)).fetchone()
        if not row:
            raise KeyError("Unknown run.")
        return json.loads(row[0])


def save(run):
    rev = run["rev"]
    run["rev"] += 1
    with database() as db:
        if db.execute("UPDATE runs SET status=?,rev=?,body=? WHERE id=? AND rev=?",
                      (run["status"], rev+1, json.dumps(run), run["id"], rev)).rowcount != 1:
            raise Conflict("Run changed. Refresh before continuing.")


def history():
    with database() as db:
        return [dict(id=r[0], status=r[1], name=r[2], mode=r[3], created=r[4])
                for r in db.execute("""SELECT id,status,json_extract(body,'$.name'),
                json_extract(body,'$.mode'),json_extract(body,'$.created')
                FROM runs ORDER BY rowid DESC""")]


def action(rid, verb, ids=None):
    run = read(rid)
    if verb == "cancel" and run["status"] in ACTIVE:
        run["status"] = "cancelled"
    elif verb == "retry" and run["status"] in ("cancelled", "failed"):
        if run["retries"] >= 3:
            raise Conflict("Retry limit reached. Start a new run.")
        run.update(status="queued", retries=run["retries"]+1, error="",
                   deadline=time.time() + (3600 if run["mode"] == "worker" else 900))
        for task in pending(run).values():
            task["attempts"] = 0
            task.pop("dispatched", None)
    elif verb == "approve" and run["status"] == "review":
        valid = {f["id"] for f in run["findings"] if f["verified"] and eligible(run, f)}
        if not ids or len(ids) != len(set(ids)) or not set(ids) <= valid:
            raise Conflict("Select only checked proposals.")
        run["diff"] = patch(run["name"], run["html"], run["findings"], ids)
        run.update(approved=ids, status="approved")
    elif verb == "delete" and run["status"] not in ACTIVE:
        with database() as db:
            if db.execute("DELETE FROM runs WHERE id=? AND rev=?", (rid, run["rev"])).rowcount != 1:
                raise Conflict("Run changed.")
        return
    else:
        raise Conflict("Action unavailable at this stage.")
    event(run, "reviewer", verb, ", ".join(ids or []) or run["status"])
    save(run)
    return run


def pending(run):
    return {k: t for k, t in run["tasks"].items() if t["result"] is None}


def submit(rid, key, reply):
    run = read(rid)
    if (run["status"] != "waiting" or key not in pending(run) or run["calls"] >= 80
            or time.time() >= run["deadline"] or run["mode"] != "worker"):
        raise Conflict("Task is no longer open.")
    task = run["tasks"][key]
    if task.get("dispatched"):
        raise Conflict("A hosted worker already claimed this task.")
    run["calls"] += 1
    task["attempts"] += 1
    try:
        result = validate(run, task, reply)
    except (ValueError, TypeError):
        event(run, task["role"], "rejected", "Invalid call or unsupported evidence.")
        if task["attempts"] >= 3:
            run.update(status="failed", error="Worker response limit reached.")
        save(run)
        raise Conflict("Rejected. Check schema, ids, tool, choice and evidence.") from None
    task["result"] = result
    event(run, task["role"], "received", key)
    if not pending(run):
        run["status"] = "queued"
    save(run)


def tick(rid):
    run = read(rid)
    if run["status"] not in ACTIVE:
        return
    if time.time() >= run["deadline"] or (run["calls"] >= 80 and pending(run)):
        run.update(status="failed", error="Time or inference budget reached.")
    elif not pending(run):
        run["status"] = "running"
        try:
            advance(run)
        except Exception as error:
            run = read(rid)
            if run["status"] not in ACTIVE:
                return
            run.update(status="failed", error="Inspect markup and retry. " + type(error).__name__)
    elif run["mode"] == "worker":
        if run["status"] == "waiting":
            return
        run["status"] = "waiting"
        event(run, "queue", "waiting", "Inference worker required.")
    else:
        key, task = next(iter(pending(run).items()))
        if task["attempts"] >= 2:
            run.update(status="failed", error="Local model response failed. Check the server or retry.")
        else:
            run["calls"] += 1
            task["attempts"] += 1
            event(run, task["role"], "inference", key)
            save(run)
            try:
                result = validate(run, task, infer(task))
                if time.time() >= run["deadline"]:
                    run.update(status="failed", error="Inference deadline exceeded.")
                else:
                    task["result"] = result
                    event(run, task["role"], "received", key)
            except Exception as error:
                event(run, task["role"], "rejected", type(error).__name__)
    if run["status"] == "failed":
        event(run, "queue", "failed", run["error"])
    save(run)


def scheduler(stop, local_only=False):
    """One serial consumer per lane so model latency cannot starve offline reviews."""
    while not stop.is_set():
        active = False
        try:
            with database() as db:
                rows = db.execute("""SELECT id FROM runs
                    WHERE (status IN ('queued','running')
                        OR (status='waiting' AND json_extract(body,'$.deadline') <= ?))
                    AND (json_extract(body,'$.mode')='local') = ?
                    ORDER BY rowid""", (time.time(), local_only)).fetchall()
            for rid, in rows:
                if stop.is_set():
                    return
                try:
                    tick(rid)
                    active = True
                except (KeyError, Conflict):
                    continue
        except sqlite3.Error:
            stop.wait(1)
        stop.wait(.02 if active else .35)
