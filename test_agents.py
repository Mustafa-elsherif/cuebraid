"""Failure recovery, isolation and contract checks with synthetic faults."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
import shutil
import threading
import time
import unittest
from unittest.mock import patch

import agents
import jobs
from experiment import drive


class Agents(unittest.TestCase):
    def setUp(self):
        folder = Path.cwd() / ("test-" + secrets.token_hex(10))
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder)
        self.addCleanup(setattr, jobs, "BASE", jobs.BASE)
        jobs.BASE = folder
        jobs.migrate()
        self.page = '<button data-label="Save draft"></button>'

    def create(self, mode="worker", page=None):
        return jobs.create("test.html", page or self.page, mode)["id"]

    def test_idempotent_concurrent_creation_and_recovery(self):
        key = secrets.token_hex(20)
        with ThreadPoolExecutor(4) as pool:
            runs = list(pool.map(lambda _: jobs.create("index.html", self.page, "ranked",
                                                       request_key=key), range(8)))
        self.assertEqual(len({r["id"] for r in runs}), 1)
        self.assertEqual(len(jobs.history()), 1)
        self.assertNotIn(key, json.dumps(runs))
        with self.assertRaises(jobs.Conflict):
            jobs.create("index.html", self.page, "review", request_key=key)
        rid = runs[0]["id"]
        drive(rid)
        jobs.migrate()
        self.assertEqual(jobs.create("index.html", self.page, "ranked", request_key=key)["status"],
                         "review")
        jobs.action(rid, "delete")
        self.assertNotEqual(jobs.create("index.html", self.page, "ranked", request_key=key)["id"], rid)

    def test_separate_critic_can_block_unsafe_choice(self):
        rid = self.create(page='<a href="/bill" data-label="Click here"></a>')
        for role, tool, argument in [("planner", "lookup", "link purpose"),
                                     ("action", "propose", "Click here"),
                                     ("critic", "veto", "")]:
            run = drive(rid)
            (key, task), = jobs.pending(run).items()
            self.assertEqual(task["role"], role)
            if role == "critic":
                self.assertNotIn("specialist assessment", json.dumps(task["messages"]))
            schema = agents.response_schema(task)["properties"]["calls"]
            self.assertEqual(schema["minItems"], 1)
            slot, = schema["prefixItems"]
            options = slot.get("oneOf", [slot])
            self.assertIn(tool, [t for option in options
                                 for t in option["properties"]["tool"]["enum"]])
            self.assertTrue(all(o["properties"]["id"] == {"const": "F1"} for o in options))
            cite = "" if role == "planner" else run["findings"][0]["evidence"][0]["id"]
            jobs.submit(rid, key, {"calls": [dict(id="F1", tool=tool, argument=argument, cite=cite,
                        reason="specialist assessment" if role == "action" else "link purpose unclear")]})
        result = drive(rid)
        self.assertEqual(result["status"], "review")
        self.assertTrue(result["findings"][0]["veto"])
        self.assertFalse(result["diff"])
        with self.assertRaises(jobs.Conflict):
            jobs.action(rid, "approve", ["F1"])

    def test_batch_isolation_and_duplicate_ids(self):
        run = drive(self.create(page=self.page * 6 + "<img src='private.png'>"))
        first, last = jobs.pending(run).values()
        self.assertEqual(last["ids"], ["F7"])
        self.assertNotIn("private.png", json.dumps(first["messages"]))
        self.assertEqual(agents.response_schema(first)["properties"]["calls"]["maxItems"], 6)
        call = dict(id="F1", tool="lookup", argument="name", cite="", reason="look up label")
        with self.assertRaises(ValueError):
            agents.validate(run, first, {"calls": [call] * 6})
        for bad in ("\u202econceal", "   ", "next\nline"):
            with self.assertRaises(ValueError):
                agents.validate(run, last, {"calls": [dict(call, id="F7", reason=bad)]})

    def test_bad_model_stops_after_two_attempts(self):
        rid = self.create("local")
        with patch("jobs.infer", return_value={"calls": []}) as model:
            result = drive(rid)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(result["status"], "failed")
        self.assertFalse(result["diff"])
        self.assertEqual(result["calls"], 2)

    def test_model_endorsement_cannot_authorize_uncertain_choices(self):
        source = ('<figure><img src="a.jpg"><figcaption>Photo 9</figcaption></figure>'
                  '<button data-label="Go"></button>'
                  '<button data-label="Pay now" data-tooltip="Cancel order"></button>')
        run = drive(self.create(page=source))
        for f in run["findings"]:
            agents.propose(f, next(iter(f["edits"])), "endorsed")
        agents.finalize(run)
        self.assertEqual(len(run["findings"]), 3)
        self.assertTrue(all(f["veto"] and not f["verified"] for f in run["findings"]))
        self.assertEqual(run["diff"], "")
        run["findings"][0]["verified"] = True
        jobs.save(run)
        with self.assertRaises(jobs.Conflict):
            jobs.action(run["id"], "approve", ["F1"])

    def test_inflight_cancellation_does_not_block_offline_work(self):
        entered, release, stop = threading.Event(), threading.Event(), threading.Event()

        def delayed(task):
            entered.set()
            release.wait(10)
            return {"calls": [dict(id="F1", tool="lookup", argument="label", cite="", reason="test")]}

        threads = [threading.Thread(target=jobs.scheduler, args=(stop, local)) for local in (True, False)]
        with patch("jobs.infer", side_effect=delayed):
            rid = self.create("local")
            for t in threads:
                t.start()
            try:
                self.assertTrue(entered.wait(5))
                jobs.action(rid, "cancel")
                fast = self.create("ranked")
                end = time.monotonic() + 5
                while time.monotonic() < end and jobs.read(fast)["status"] in jobs.ACTIVE:
                    time.sleep(.05)
                self.assertEqual(jobs.read(fast)["status"], "review")
            finally:
                stop.set()
                release.set()
                for t in threads:
                    t.join(5)
                    self.assertFalse(t.is_alive())
        self.assertEqual(jobs.read(rid)["status"], "cancelled")
        self.assertEqual(len(jobs.pending(jobs.read(rid))), 1)

    def test_late_result_is_discarded(self):
        rid = self.create("local")
        jobs.tick(rid)
        deadline = jobs.read(rid)["deadline"]
        reply = {"calls": [dict(id="F1", tool="lookup", argument="name", cite="", reason="test")]}
        with patch("jobs.infer", return_value=reply), patch("jobs.time.time", side_effect=[0, deadline]):
            jobs.tick(rid)
        self.assertEqual(jobs.read(rid)["status"], "failed")
        self.assertEqual(len(jobs.pending(jobs.read(rid))), 1)
