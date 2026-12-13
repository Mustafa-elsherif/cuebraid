"""Optional visual gate. Run only against an isolated server and synthetic sample."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

output = Path(os.environ.get("CUE_SCREENS", "screens"))
output.mkdir(exist_ok=True)
home = Path(os.environ.get("CUE_HOME", ".state")) / secrets.token_hex(12)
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
            print(engine, browser.version, flush=True)
            for width, height in [(360, 780), (768, 1024), (1366, 768), (1920, 1080)]:
                page = browser.new_page(viewport=dict(width=width, height=height))
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(url)
                page.fill("#secret", token)
                page.press("#secret", "Enter")
                page.locator("#sample").click()
                expect(page.locator("#mode")).to_have_value("review")
                page.select_option("#mode", "review")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.screenshot(path=str(output / f"{engine}-editor-{width}.png"), full_page=True)
                page.click("#run")
                page.wait_for_selector("#inspection button")
                assert page.locator("#items .item").count() == 4
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                expect(page.locator("#inspection mark")).to_have_text(' for="email"')
                expect(page.locator("#approve")).to_be_disabled()
                page.screenshot(path=str(output / f"{engine}-{width}.png"), full_page=True)
                page.locator("#items button").last.press("Enter")
                expect(page.locator("#inspection")).to_be_focused()
                expect(page.locator("#inspection button")).to_have_count(0)
                expect(page.locator("#next")).to_be_disabled()
                page.locator("#items button").first.press("Enter")
                page.locator(".select-change").press("Enter")
                page.click("#approve")
                expect(page.locator("#back")).to_be_focused()
                page.keyboard.press("Escape")
                expect(page.locator("#approve")).to_be_focused()
                page.keyboard.press("Enter")
                expect(page.locator("#content mark")).to_have_count(1)
                page.locator("#accept").press("Enter")
                with page.expect_download() as d:
                    page.click("#download")
                patch = d.value.path().read_text(encoding="utf8")
                assert 'for="email"' in patch and "aria-label" not in patch
                assert d.value.suggested_filename == "account.html.patch"
                if width == 360:
                    page.click("#history")
                    page.fill("#filter", "unknown")
                    expect(page.locator("#runs button")).to_have_count(0)
                    page.fill("#filter", "ACCOUNT")
                    page.locator("#runs button").first.click()
                    expect(page.locator("#download")).to_be_visible()
                    page.click("#delete")
                    page.click("#accept")
                    expect(page.locator("#runs button")).to_have_count(0)
                    page.click("#settings")
                    page.select_option("#defaultMode", "ranked")
                    page.click("#options .primary")
                    page.reload()
                    expect(page.locator("#mode")).to_have_value("ranked")
                    source = b'<label>City</label>\r\n<input id="city">\r\n'
                    page.set_input_files("#file", {
                        "name": "city.html", "mimeType": "text/html", "buffer": source,
                    })
                    expect(page.locator("#format")).to_contain_text("CRLF")
                    page.click("#run")
                    expect(page.locator("#state")).to_contain_text("Offline ranking")
                    page.click(".select-change")
                    page.click(".review-here")
                    page.click("#accept")
                    with page.expect_download() as ranked:
                        page.click("#download")
                    assert b'for="city">City</label>\r\n' in ranked.value.path().read_bytes()
                # Every viewport starts with an empty review history, including
                # the second engine using the same isolated test database.
                page.click("#delete")
                page.click("#accept")
                expect(page.locator("#historyView")).to_be_visible()
                expect(page.locator("#runs button")).to_have_count(0)
                page.click("#settings")
                page.click("#logout")
                expect(page.locator("#secret")).to_be_visible()
                assert not page.evaluate("sessionStorage.getItem('cuebraid-token')")
                assert not errors, errors
                print(f"{width} × {height} passed", flush=True)
                page.close()
            browser.close()
finally:
    proc.terminate()
    proc.wait(timeout=10)
