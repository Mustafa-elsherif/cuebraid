"""Synthetic controls and protocol faults. No generated replies substitute for inference."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
import unittest

import jobs
import markup
from experiment import drive


class Parsing(unittest.TestCase):
    def test_relationships(self):
        broken = '<div id="t"></div><select aria-labelledby="t" data-tooltip="City"></select>'
        findings = markup.scan(broken)
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0]["edits"])
        self.assertEqual(markup.scan(broken.replace('></div>', '>Town</div>')), [])
        self.assertEqual(markup.scan('<a href="/"><img title="Home"></a>'), [])
        self.assertEqual(len(markup.scan('<a href="/"><img alt="Home" hidden></a>')), 1)
    def test_negative_controls(self):
        source = ('<button>Close</button><input type=hidden><a href="/"><img alt="Home"></a>'
                  '<input aria-label="X"><label for="f">Name</label><input id="f">'
                  '<img alt=""><template><input></template><label>Email<input></label>'
                  '<iframe title="Video"></iframe><div hidden><button></button></div>')
        self.assertEqual(markup.scan(source), [])

    def test_limits(self):
        for bad in ('<input id="x" id="x">', '<div>'*100, '<button></button>'*41):
            with self.assertRaises(ValueError):
                markup.scan(bad)

    def test_abstentions(self):
        source = ('<input id="f" placeholder="000"><button data-label="Y" aria-label=""></button>'
                  '<input data-tooltip="Z" id="f"><img src="house.jpg">')
        fs = markup.scan(source)
        self.assertEqual(len(fs), 4)
        self.assertFalse(any(f["edits"] for f in fs))

    def test_source_fidelity(self):
        text = '\ufeff<label>السعر</label>\r\n<input id="price">\r\n<button data-label="A &amp; B"></button>'
        fs = markup.scan(text)
        for f in fs:
            f["proposal"] = f["candidates"][0]
        after = markup.check(text, fs, ["F1", "F2"])
        self.assertEqual(after, text.replace("<label>", '<label for="price">').replace(
            'B">', 'B" aria-label="A &amp; B">'))
        self.assertIn("No newline at end", markup.patch("a.html", text, fs, ["F1", "F2"]))

    def test_no_authored_markup_execution(self):
        html = '<button data-tooltip="&quot;&gt;&lt;script&gt;"> </button>'
        f = markup.scan(html)[0]
        f["proposal"] = f["candidates"][0]
        result = markup.check(html, [f], ["F1"])
        self.assertNotIn("<script", result)


class Workflow(unittest.TestCase):
    def setUp(self):
        previous = jobs.BASE
        jobs.BASE = Path.cwd() / ("test-" + secrets.token_hex(10))
        jobs.BASE.mkdir()
        self.addCleanup(setattr, jobs, "BASE", previous)
        self.addCleanup(shutil.rmtree, jobs.BASE)
        jobs.migrate()
        self.source = '<button data-label="Next"></button>'

    def waiting(self):
        return drive(jobs.create("one.html", self.source, "worker")["id"])

    def test_cancel_recover_duplicate(self):
        r = self.waiting()
        key = next(iter(r["tasks"]))
        jobs.action(r["id"], "cancel")
        with self.assertRaises(jobs.Conflict):
            jobs.submit(r["id"], key, {})
        with self.assertRaises(jobs.Conflict):
            jobs.save(r)
        jobs.migrate()
        jobs.action(r["id"], "retry")
        recovered = drive(r["id"])
        self.assertEqual(recovered["tasks"], r["tasks"])
        self.assertEqual(recovered["status"], "waiting")

    def test_deadline(self):
        r = self.waiting()
        r["deadline"] = 0
        jobs.save(r)
        jobs.tick(r["id"])
        self.assertEqual(jobs.read(r["id"])["status"], "failed")

    def test_worker_capabilities(self):
        r = self.waiting()
        key = next(iter(r["tasks"]))
        for tool in ("approve", "propose", "veto"):
            with self.assertRaises(jobs.Conflict):
                jobs.submit(r["id"], key, {"calls": [dict(id="F1", tool=tool,
                            argument="Next", cite="H44", reason="test")]})
        self.assertEqual(jobs.read(r["id"])["status"], "failed")

    def test_author_and_citation_boundaries(self):
        r = self.waiting()
        key = next(iter(r["tasks"]))
        call = dict(id="F1", tool="lookup", argument="button purpose", cite="", reason="test")
        jobs.submit(r["id"], key, {"calls": [call]})
        r = drive(r["id"])
        with self.assertRaises(jobs.Conflict):
            jobs.submit(r["id"], key, {"calls": [call]})
        draft = next(iter(jobs.pending(r)))
        for text, cite in [("Invented", "APG-button"), ("Next", "invented")]:
            with self.assertRaises(jobs.Conflict):
                jobs.submit(r["id"], draft, {"calls": [dict(call, argument=text, cite=cite, tool="propose")]})

    def test_approval(self):
        r = drive(jobs.create("a.html", self.source+"<img>", "review")["id"])
        for bad in ([], ["F2"], ["F1", "F1"]):
            with self.assertRaises(jobs.Conflict):
                jobs.action(r["id"], "approve", bad)
        self.assertIn('aria-label="Next"', jobs.action(r["id"], "approve", ["F1"])["diff"])
        with self.assertRaises(jobs.Conflict):
            jobs.action(r["id"], "approve", ["F1"])

    def test_generic_cue_regression(self):
        src = '<a href="/catalog" data-tooltip="Click here"></a>'
        run = drive(jobs.create("a.html", src, "review")["id"])
        self.assertFalse(run["findings"][0]["verified"])

    def test_closed_on_invalid_markup(self):
        run = drive(jobs.create("a.html", "<input id=x id=y>", "review")["id"])
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["diff"], "")

    def test_network_and_cli(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        secret = secrets.token_urlsafe(32)
        env = dict(os.environ, CUE_HOME=str(jobs.BASE), CUE_TOKEN=secret)
        process = subprocess.Popen([sys.executable, "server.py", "--port", str(port)],
                                   env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def req(path="/runs", method="GET", payload=None, code=200, **headers):
                h = {"Authorization": "Bearer "+secret, "Content-Type": "application/json", **headers}
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
                try:
                    conn.request(method, "/api/v1"+path, headers=h,
                                 body=None if payload is None else json.dumps(payload))
                    res = conn.getresponse()
                    raw = res.read()
                    self.assertEqual(res.status, code, path)
                    if code == 200:
                        self.assertIn("frame-ancestors 'none'", res.headers["Content-Security-Policy"])
                        return json.loads(raw)
                finally:
                    conn.close()

            for _ in range(100):
                try:
                    req(code=401, Authorization="Bearer wrong")
                    break
                except ConnectionError:
                    time.sleep(.1)
            else:
                self.fail("Server failed to start")
            req(code=403, Origin="https://untrusted.example")
            req(code=403, Host="untrusted.example")
            req("", code=404)
            req("/runs", "POST", {"html": "<img>", "name": "../bad.html", "mode": "review"}, 422)
            req("/runs", "POST", {"html": "<img>"*25000, "name": "a.html", "mode": "review"}, 422)
            req("/runs", "POST", {}, 415, **{"Content-Type":"text/plain"})
            req("/runs", "POST", {"html": "x"*660000}, 413)
            body = {"html": "<img>", "name": "test.html", "mode": "ranked"}
            req("/runs", "POST", body, 422, **{"Idempotency-Key": "short"})
            once = {"Idempotency-Key": secrets.token_hex(16)}
            req("/runs", "POST", body, 202, **once)
            req("/runs", "POST", body, 202, **once)
            req("/runs", "POST", dict(body, mode="review"), 409, **once)
            self.assertEqual(len(req()["runs"]), 1)

            def cli(*args, success=True):
                result = subprocess.run([sys.executable, "cue.py", "--port", str(port), *args],
                                        env=env, capture_output=True, timeout=15)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                return result.stdout

            src = jobs.BASE / "booking.html"
            src.write_bytes(Path("examples/booking.html").read_bytes())
            rid = json.loads(cli("submit", src))["id"]
            path = "/runs/" + rid
            for _ in range(100):
                run = req(path)
                if run["status"] == "review":
                    break
                time.sleep(.1)
            self.assertEqual(run["status"], "review")
            self.assertNotIn("html", run)
            self.assertNotIn("tasks", run)
            self.assertEqual(run["sha256"], hashlib.sha256(src.read_bytes()).hexdigest())
            req(path+"/patch", code=409)
            report = jobs.BASE / "report.sarif"
            cli("sarif", rid, src, report)
            self.assertEqual(len(json.loads(report.read_bytes())["runs"][0]["results"]), 6)
            req(path+"/approve", "POST", {"ids":["F1"]})
            dest = jobs.BASE / "review.patch"
            cli("patch", rid, src, dest)
            self.assertIn('for="contact"', dest.read_text(encoding="utf8"))
            self.assertNotIn('aria-label="Close dialog"', dest.read_text(encoding="utf8"))
            subprocess.run(["git","init","-q"],cwd=jobs.BASE,check=True)
            subprocess.run(["git","apply","--check","review.patch"],cwd=jobs.BASE,check=True)
            src.write_text("changed")
            cli("patch",rid,src,jobs.BASE/"copy",success=False)
            self.assertFalse((jobs.BASE/"copy").exists())
            req(path, "DELETE")
            req(path, code=404)
        finally:
            process.terminate()
            process.wait(timeout=10)
