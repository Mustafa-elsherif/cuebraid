"""Local release checks, no network or permanent credentials required."""
from importlib.metadata import version
import re
from pathlib import Path
import secrets
import xml.etree.ElementTree as ET

from server import build
from markup import scan

for path in Path(".").glob("*.py"):
    source = path.read_text(encoding="utf8")
    compile(source, path.name, "exec")
    assert not re.search(r"[ \t]+$", source, re.M), path.name
pins = Path("requirements.txt").read_text().splitlines()
locked = Path("requirements.lock").read_text().splitlines()
assert [line.split()[0] for line in locked if not line.startswith(" ")] == pins
for requirement in pins:
    name, pin = requirement.split("==")
    assert version(name) == pin, name
schema = build(secrets.token_urlsafe(), 8877).openapi()
assert "/api/v1/runs/{rid}/approve" in schema["paths"]
for svg in [*Path("web").glob("*.svg"), *Path("docs").glob("*.svg")]:
    assert ET.parse(svg).getroot().tag.endswith("svg")
for path in [*Path(".").glob("*.md"), *Path("docs").glob("*.md")]:
    for url in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf8")):
        if url.startswith(("http://", "https://")):
            continue
        name, _, fragment = url.partition("#")
        target = path.parent / name if name else path
        assert target.is_file(), (path, url)
        if fragment:
            headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf8"), re.M)
            anchors = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
            assert fragment in anchors, (path, url)
js = Path("web/app.js").read_text(encoding="utf8")
ids = re.findall(r' id="([^"]+)"', Path("web/index.html").read_text(encoding="utf8"))
assert len(set(ids)) == len(ids)
assert set(re.findall(r"\$\('([\w-]+)'\)", js)) <= set(ids)
assert not any(term in js for term in ("innerHTML", "eval(", "document.write"))
assert not scan(Path("web/index.html").read_text(encoding="utf8"))
print("Runtime pins, compilation, OpenAPI, local links, SVG and static DOM checks passed.")
