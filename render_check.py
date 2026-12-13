"""Test name changes on the two bundled examples only. No supplied pages or network."""
from pathlib import Path
import secrets
import shutil
import subprocess

from playwright.sync_api import sync_playwright

from tutorial import example


CASES = {
    "booking.html": [
        ("#contact", "Contact email"),
        ("button", "Close dialog"),
        ("a", "Explore upcoming workshops"),
        ("iframe", "Workshop availability calendar"),
    ],
    "library.html": [
        ("#card", "Library card number"),
        ("button:first-of-type", "Renew selected loans"),
        ("#branch", "Branch"),
        ("button:last-of-type", "تسجيل الخروج"),
    ],
}


def compare(browser, name, selectors, folder):
    record = example(name)
    path = folder / name
    path.write_bytes(record["html"].encode())
    changes = ",".join(f["id"] for f in record["findings"] if f["verified"])
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-"], cwd=folder, check=True,
                   input=record["patches"][changes].encode())
    page = browser.new_page(java_script_enabled=False, offline=True)
    page.route("**/*", lambda route: route.abort())
    for before in (True, False):
        page.set_content(record["html"] if before else path.read_text(encoding="utf8"))
        for selector, name_expected in selectors:
            element = page.locator(selector)
            assert element.count() == 1
            # Chromium exposes a frame title on the embedded document. Test
            # the host attribute separately from the three widget names.
            if selector == "iframe":
                assert element.get_attribute("title") == (None if before else name_expected)
            else:
                snapshot = element.aria_snapshot()
                assert (f'"{name_expected}"' in snapshot) == (not before), (selector, snapshot)
    page.close()


if __name__ == "__main__":
    work = Path.cwd() / ("test-" + secrets.token_hex(10))
    work.mkdir()
    try:
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        with sync_playwright() as p:
            for engine in (p.chromium, p.firefox):
                browser = engine.launch()
                for name, selectors in CASES.items():
                    compare(browser, name, selectors, work)
                    print(engine.name, name, "before/after passed", flush=True)
                browser.close()
    finally:
        shutil.rmtree(work)
