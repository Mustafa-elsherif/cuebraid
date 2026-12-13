"""Optional visual gate. Run only against an isolated server and synthetic sample."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

output = Path("screens")
output.mkdir(exist_ok=True)
home = Path(".state") / secrets.token_hex(12)
token = secrets.token_urlsafe(32)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
env = dict(os.environ, CUE_HOME=str(home), CUE_TOKEN=token)
proc = subprocess.Popen([sys.executable, "server.py", "--port", str(port)], env=env)
try:
    for _ in range(50):
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as res:
                assert res.status == 200
            break
        except OSError:
            time.sleep(.3)
    else:
        raise RuntimeError("Server startup failed.")
    with sync_playwright() as playwright:
        for engine in ("chromium", "firefox"):
            browser = getattr(playwright, engine).launch()
            for width, height in [(360, 780), (768, 1024), (1366, 768), (1920, 1080)]:
                page = browser.new_page(viewport=dict(width=width, height=height))
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(url)
                page.fill("#secret", token)
                page.press("#secret", "Enter")
                page.locator("#sample").click()
                page.select_option("#mode", "review")
                page.click("#run")
                page.wait_for_selector("#inspection button")
                assert page.locator("#items .item").count() == 4
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.screenshot(path=str(output / f"{engine}-{width}.png"), full_page=True)
                page.locator("#inspection button").press("Enter")
                page.click("#approve")
                page.click("#accept")
                with page.expect_download() as d:
                    page.click("#download")
                assert 'for="email"' in d.value.path().read_text(encoding="utf8")
                assert not errors, errors
                page.close()
            browser.close()
finally:
    proc.terminate()
    proc.wait(timeout=10)
