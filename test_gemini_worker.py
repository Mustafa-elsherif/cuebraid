"""Offline transport fault tests. No credentials or external connections."""
import json
from pathlib import Path
import secrets
import shutil
import unittest
from unittest.mock import patch

import gemini_worker as hosted
import jobs
from experiment import drive


class HostedWorker(unittest.TestCase):
    def setUp(self):
        folder = Path.cwd() / ("test-" + secrets.token_hex(10))
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder)
        self.addCleanup(setattr, jobs, "BASE", jobs.BASE)
        jobs.BASE = folder
        jobs.migrate()
        self.page = '<button data-label="Save"></button>'
        self.rid = jobs.create("a.html", self.page, "worker")["id"]
        self.run = drive(self.rid)
        self.reply = {"calls": [dict(id="F1", tool="lookup", argument="action",
                                     cite="", reason="Check the button purpose.")]}

    @patch("gemini_worker.http.client.HTTPSConnection")
    def test_fixed_destination_and_claim(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"candidates": [{
            "finishReason": "STOP", "content": {"parts": [
                {"thought": True, "text": "never retain"},
                {"text": json.dumps(self.reply)}]}}]}).encode()
        secret = secrets.token_hex()
        stale = jobs.read(self.rid)
        self.assertEqual(hosted.process(self.rid, secret, 1, True), ("waiting", 1))
        with self.assertRaises(jobs.Conflict):
            hosted.dispatch(stale, secret)
        conn.request.assert_called_once()
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/v1beta/models/gemma-4-31b-it:generateContent")
        self.assertEqual(connection.call_args.args[0], "generativelanguage.googleapis.com")
        self.assertEqual(headers["x-goog-api-key"], secret)
        self.assertNotIn(secret, path + body.decode())
        state = json.dumps(jobs.read(self.rid))
        self.assertNotIn(secret, state)
        self.assertNotIn("never retain", state)

    @patch("gemini_worker.http.client.HTTPSConnection")
    def test_reject_redirect_rate_limit_and_bad_payload_without_retry(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        for index, (status, payload) in enumerate([(302, b""), (429, b""),
                                                   (200, b"x" * 65537), (200, b"{}")]):
            if index:
                jobs.action(self.rid, "retry")
                self.run = drive(self.rid)
            response.status = status
            response.read.return_value = payload
            with self.assertRaises(hosted.Unavailable):
                hosted.dispatch(self.run, "test")
            failed = jobs.read(self.rid)
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["calls"], index + 1)
            self.assertEqual(conn.request.call_count, index + 1)

    @patch("gemini_worker.generate")
    def test_cancellation_and_explicit_crash_recovery(self, generate):
        generate.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            hosted.dispatch(self.run, "test")
        with self.assertRaises(jobs.Conflict):
            hosted.dispatch(jobs.read(self.rid), "test")
        with self.assertRaises(jobs.Conflict):
            jobs.submit(self.rid, next(iter(self.run["tasks"])), self.reply)
        jobs.action(self.rid, "cancel")
        jobs.action(self.rid, "retry")
        generate.side_effect = lambda *_: (jobs.action(self.rid, "cancel"), self.reply)[1]
        with self.assertRaises(jobs.Conflict):
            hosted.dispatch(drive(self.rid), "test")
        self.assertEqual(jobs.read(self.rid)["status"], "cancelled")
        self.assertEqual(generate.call_count, 2)

    @patch("gemini_worker.generate")
    def test_never_upload_offline_or_expired_runs(self, generate):
        with self.assertRaises(jobs.Conflict):
            hosted.process(jobs.create("a.html", self.page, "ranked")["id"], "test", 1, True)
        self.run["deadline"] = 0
        with self.assertRaises(jobs.Conflict):
            hosted.dispatch(self.run, "test")
        generate.assert_not_called()

    @patch("gemini_worker.http.client.HTTPSConnection")
    def test_reject_unlisted_model_before_connection(self, connection):
        with self.assertRaises(ValueError):
            hosted.generate({}, "test", "unlisted")
        connection.assert_not_called()
