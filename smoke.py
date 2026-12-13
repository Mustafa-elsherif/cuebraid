"""Exercise a newly started, isolated server using a synthetic page and owner token."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import time

from cue import api


def smoke(port, mode):
    folder = Path.cwd() / ("test-" + secrets.token_hex(10))
    folder.mkdir()
    try:
        source = Path("examples/library.html").read_bytes()
        run = api(port, "", dict(mode=mode, name="library.html", html=source.decode()))
        route = "/" + run["id"]
        start = time.monotonic()
        while run["status"] in ("queued", "running") and time.monotonic() - start < 300:
            time.sleep(.3)
            run = api(port, route)
        assert run["status"] == "review", (run["status"], run["error"])
        assert run["sha256"] == hashlib.sha256(source).hexdigest()
        assert len(run["findings"]) == 6
        accepted = {"F1": "Library card number", "F2": "Renew selected loans",
                    "F4": "Branch", "F6": "تسجيل الخروج"}
        ids = [f["id"] for f in run["findings"]
               if f["verified"] and accepted.get(f["id"]) == f["proposal"]]
        assert ids and (mode == "local" or len(ids) == 4)
        print(json.dumps({"mode": mode, "seconds_to_review": round(time.monotonic()-start, 2),
                          "verified_key_matches": ids, "events": len(run["events"])}))
        approved = api(port, route + "/approve", {"ids": ids})
        assert approved["status"] == "approved" and approved["approved"] == ids
        diff = api(port, route + "/patch")
        assert diff.decode() == approved["diff"]
        (folder / "library.html").write_bytes(source)
        subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-"],
                       input=diff, cwd=folder, check=True)
        assert source != (folder / "library.html").read_bytes()
        print("Approved synthetic selection downloaded and applied.")
    finally:
        shutil.rmtree(folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--mode", choices=["ranked", "local"], default="ranked")
    args = parser.parse_args()
    smoke(args.port, args.mode)
