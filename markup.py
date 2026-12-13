"""Read inert static HTML, build author-cue edges and verify byte-local insertions."""
import difflib
import re
from collections import Counter
from html import escape
from html.parser import HTMLParser

from bs4 import BeautifulSoup

VOID = set("area base br col embed hr img input link meta param source track wbr".split())
KINDS = {"img": "image", "iframe": "frame", "a": "link", "input": "input",
         "button": "button", "textarea": "textarea", "select": "select"}
FORMS = {"input", "select", "textarea"}


class Tree(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.starts = [0] + [m.end() for m in re.finditer("\n", source)]
        self.nodes = []
        self.stack = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        line, col = self.getpos()
        if len(self.nodes) >= 4000 or len(self.stack) > 80:
            raise ValueError("Reduce page complexity or check closing tags.")
        data = dict(attrs)
        if len(data) != len(attrs):
            raise ValueError("Duplicate attribute on line %d." % line)
        parent = self.stack[-1] if self.stack else None
        hidden = "hidden" in data or str(data.get("aria-hidden")).lower() == "true"
        hidden |= tag in {"template", "script", "style", "noscript"}
        raw = self.get_starttag_text()
        node = dict(tag=tag, attrs={k: v or "" for k, v in attrs}, line=line,
                    start=self.starts[line - 1] + col, raw=raw, text="", parent=parent,
                    hidden=hidden or bool(parent and parent["hidden"]), svg="")
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not self.stack or self.stack[-1]["hidden"]:
            return
        for node in self.stack:
            if len(node["text"]) < 300:
                node["text"] += data[:300]
            if self.stack[-1]["tag"] == "title" and len(node["svg"]) < 300:
                node["svg"] += data[:300]


def clean(text):
    return " ".join(text.split())


def ancestor(node, tag):
    p = node["parent"]
    while p and p["tag"] != tag:
        p = p["parent"]
    return p


def scan(source: str) -> list[dict]:
    nodes = Tree(source).nodes
    ids = Counter(n["attrs"]["id"] for n in nodes if n["attrs"].get("id"))
    by_id = {n["attrs"]["id"]: n for n in nodes if n["attrs"].get("id")}

    def named(attrs):
        if clean(attrs.get("aria-label", "")) or clean(attrs.get("title", "")):
            return True
        for ref in attrs.get("aria-labelledby", "").split():
            if ids[ref] == 1:
                target = by_id[ref]
                if clean(target["text"]) or clean(target["attrs"].get("aria-label", "")):
                    return True
        return False
    labels = {n["attrs"].get("for") for n in nodes if n["tag"] == "label"
              and clean(n["text"]) and not n["hidden"] and n["attrs"].get("for")}
    findings = []
    for i, node in enumerate(nodes):
        tag, attrs = node["tag"], node["attrs"]
        kind = KINDS.get(tag)
        if not kind or node["hidden"]:
            continue
        typ = attrs.get("type", "text").lower()
        if tag == "input":
            if typ in {"submit", "reset", "hidden"}:
                continue
            if typ in {"button", "image"}:
                kind = "button"
                if clean(attrs.get("value" if typ == "button" else "alt", "")):
                    continue
        if tag == "a" and "href" not in attrs:
            continue
        if tag == "img" and ("alt" in attrs or attrs.get("role") in ("presentation", "none")):
            continue
        if named(attrs):
            continue
        if kind in ("button", "link") and clean(node["text"]):
            continue
        if kind in ("button", "link") and any(
            n["tag"] == "img" and not n["hidden"]
            and (clean(n["attrs"].get("alt", "")) or named(n["attrs"]))
            and ancestor(n, tag) is node for n in nodes
        ):
            continue
        ident = attrs.get("id", "")
        wrapper = ancestor(node, "label")
        if kind in FORMS and (ident in labels or (wrapper and clean(wrapper["text"]))):
            continue
        cues = {}
        edits = {}
        attr = {"frame": "title", "image": "alt"}.get(kind, "aria-label")
        unsafe = any(k in attrs for k in ("aria-labelledby", "aria-label", "role", attr))
        unsafe |= bool(ident and ids[ident] > 1) or len(node["raw"]) > 600
        unsafe |= tag == "img" and bool(ancestor(node, "button") or ancestor(node, "a"))
        unsafe |= bool(re.search(r"{{|<%|\$\{|[<>].*[<>].*[<>]", node["raw"]))
        unsafe |= any(c in node["raw"] for c in ("\u202e", "\u202d", "\u2066", "\u2067"))

        def cue(value, origin, target=node, key=attr, replacement=None):
            value = clean(value)
            if not value or len(value) > 100 or not any(c.isalnum() for c in value):
                return
            cues.setdefault(value, origin)
            if unsafe or origin == "placeholder" or value in edits:
                return
            raw = target["raw"]
            match = re.search(r"\s*/?>$", raw)
            if not match or len(raw) > 600:
                return
            at = match.start()
            insert = ' %s="%s"' % (key, escape(replacement or value, quote=True))
            edits[value] = dict(offset=target["start"] + at, insert=insert,
                                before=raw, after=raw[:at] + insert + raw[at:],
                                key=key, value=replacement or value, target=target["start"])

        if i and kind in FORMS:
            prev = nodes[i - 1]
            between = source[prev["start"] + len(prev["raw"]):node["start"]]
            if (prev["tag"] == "label" and prev["parent"] is node["parent"]
                    and not prev["hidden"] and "for" not in prev["attrs"]
                    and re.fullmatch(r"[^<>]*</label\s*>\s*", between, re.I)
                    and re.fullmatch(r"[A-Za-z][\w:.-]*", ident)):
                cue(prev["text"], "adjacent label", prev, "for", ident)
        cue(attrs.get("data-tooltip", ""), "tooltip")
        cue(attrs.get("data-label", ""), "author label")
        cue(attrs.get("placeholder", ""), "placeholder")
        if kind == "image" and ancestor(node, "figure"):
            figure = ancestor(node, "figure")
            for cap in nodes:
                if cap["tag"] == "figcaption" and cap["parent"] is figure and not cap["hidden"]:
                    cue(cap["text"], "figure caption")
        if len(findings) >= 40:
            raise ValueError("More than 40 findings. Split into smaller fragments.")
        findings.append(dict(id=f"F{len(findings)+1}", kind=kind, line=node["line"],
                             snippet=node["raw"][:600], issue={
                                 "image": "Missing alt attribute. Establish the image purpose.",
                                 "frame": "Frame lacks a descriptive title.",
                                 "link": "Link has no evident destination name.",
                                 "button": "Button lacks an evident action name."
                             }.get(kind, "No associated label detected for this form control."),
                             candidates=list(cues), origins=cues, edits=edits, offset=node["start"],
                             proposal="", reason="", verified=False, before="", after="", evidence=[]))
        if attrs.get("aria-labelledby"):
            findings[-1]["issue"] = "Could not confirm referenced text. Inspect label targets manually."
        elif attrs.get("placeholder") and kind in FORMS:
            findings[-1]["issue"] = "No persistent label detected. A placeholder may supply a fallback name."
    return findings


def apply(source, selected):
    seen = set()
    result = source
    for edit in sorted(selected, key=lambda e: -e["offset"]):
        pos = edit["offset"]
        if pos in seen or not source.startswith(edit["before"], edit["target"]):
            raise ValueError("Overlapping or stale source edit.")
        seen.add(pos)
        result = result[:pos] + edit["insert"] + result[pos:]
    return result


def check(source, findings, chosen):
    """Independent parser checks tag identity and exactly the authorized attributes."""
    edits = [f["edits"][f["proposal"]] for f in findings if f["id"] in chosen]
    if len(edits) != len(chosen):
        raise ValueError("Unknown edit.")
    out = apply(source, edits)
    expected = {e["target"]: e for e in edits}
    left = BeautifulSoup(source, "html.parser").find_all(True)
    right = BeautifulSoup(out, "html.parser").find_all(True)
    tree = Tree(source)
    if len(tree.nodes) != len(left) or len(left) != len(right):
        raise ValueError("Markup parsers disagree.")
    for n, a, b in zip(tree.nodes, left, right):
        attrs = dict(a.attrs)
        if n["start"] in expected:
            e = expected[n["start"]]
            if e["key"] in attrs:
                raise ValueError("Existing attribute.")
            attrs[e["key"]] = e["value"]
        if n["tag"] != a.name or a.name != b.name or b.attrs != attrs:
            raise ValueError("Unexpected markup change.")
    remaining = [f["snippet"] for f in findings if f["id"] not in chosen]
    if [f["snippet"] for f in scan(out)] != remaining:
        raise ValueError("Unexpected scanner result.")
    return out


def patch(name, source, findings, chosen):
    result = check(source, findings, chosen)
    def lines_of(text):
        return re.findall(r"[^\n]*\n|[^\n]+$", text)
    lines = difflib.unified_diff(lines_of(source), lines_of(result),
                                 "a/" + name, "b/" + name)
    return "".join(s if s.endswith("\n") else s + "\n\\ No newline at end of file\n" for s in lines)
