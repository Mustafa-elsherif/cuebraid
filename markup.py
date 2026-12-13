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
LABELABLE = FORMS | {"button", "meter", "output", "progress"}
UNSAFE_CUE = re.compile(r"{{|{%|<%|\$\{|[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


class Tree(HTMLParser):
    # Raw and escapable text can contain literal markup examples. Never
    # manufacture controls inside that text, including frame fallback text.
    CDATA_CONTENT_ELEMENTS = ("script", "style", "title", "textarea", "iframe",
                              "xmp", "noembed", "noframes", "noscript")

    def __init__(self, source):
        super().__init__()
        self.starts = [0] + [m.end() for m in re.finditer("\n", source)]
        self.nodes = []
        self.stack = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        line, col = self.getpos()
        if tag == "plaintext":
            raise ValueError("Legacy plaintext cannot be reviewed safely.")
        if len(self.nodes) >= 4000 or len(self.stack) > 80:
            raise ValueError("Reduce page complexity or check closing tags.")
        data = dict(attrs)
        if len(data) != len(attrs):
            raise ValueError("Duplicate attribute on line %d." % line)
        parent = self.stack[-1] if self.stack else None
        hidden = "hidden" in data or "inert" in data or str(data.get("aria-hidden")).lower() == "true"
        hidden |= tag in {"template", "script", "style", "noscript"}
        raw = self.get_starttag_text()
        node = dict(tag=tag, attrs={k: v or "" for k, v in attrs}, line=line,
                    start=self.starts[line - 1] + col, raw=raw, text="", parent=parent,
                    hidden=hidden or bool(parent and parent["hidden"]))
        self.nodes.append(node)
        if tag in LABELABLE and not (tag == "input" and node["attrs"].get("type", "").lower() == "hidden"):
            label = ancestor(node, "label")
            if label:
                label.setdefault("control", node["start"])
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        if tag in self.CDATA_CONTENT_ELEMENTS:
            raise ValueError("Use an explicit closing tag for text elements.")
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
        inside_control = False
        for node in reversed(self.stack):
            if node["tag"] == "label" and inside_control:
                continue  # An option or field value is not a persistent label.
            if len(node["text"]) < 300:
                node["text"] += data[:300]
            inside_control |= node["tag"] in LABELABLE


def clean(text):
    return " ".join(text.split())


def ancestor(node, tag):
    p = node["parent"]
    while p and p["tag"] != tag:
        p = p["parent"]
    return p


def scan(source: str) -> list[dict]:
    return _findings(source, Tree(source).nodes)


def _findings(source, nodes):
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
              and clean(n["text"]) and not n["hidden"] and ids[n["attrs"].get("for")] == 1}
    named_parents = set()
    figure_images = Counter()
    captions = {}
    for n in nodes:
        if n["hidden"]:
            continue
        if n["tag"] == "img":
            figure = ancestor(n, "figure")
            if figure:
                figure_images[figure["start"]] += 1
            if clean(n["attrs"].get("alt", "")) or named(n["attrs"]):
                for parent_tag in ("button", "a"):
                    parent = ancestor(n, parent_tag)
                    if parent:
                        named_parents.add(parent["start"])
        elif n["tag"] == "figcaption" and n["parent"] and n["parent"]["tag"] == "figure":
            captions.setdefault(n["parent"]["start"], []).append(n["text"])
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
        if node["start"] in named_parents:
            continue
        ident = attrs.get("id", "")
        wrapper = ancestor(node, "label")
        implicit = (wrapper and "for" not in wrapper["attrs"]
                    and wrapper.get("control") == node["start"] and clean(wrapper["text"]))
        if tag in LABELABLE and (ident in labels or implicit):
            continue
        cues = {}
        edits = {}
        attr = {"frame": "title", "image": "alt"}.get(kind, "aria-label")
        if tag == "input" and typ == "image":
            attr = "alt"
        unsafe = any(k in attrs for k in ("aria-labelledby", "aria-label", "role", attr))
        unsafe |= bool(ident and ids[ident] > 1) or len(node["raw"]) > 600
        unsafe |= tag == "img" and bool(ancestor(node, "button") or ancestor(node, "a"))
        unsafe |= tag in LABELABLE and wrapper is not None
        unsafe |= bool(UNSAFE_CUE.search(node["raw"]))
        unsafe |= node["raw"].count("<") > 1 or node["raw"].count(">") > 1

        def cue(value, origin, target=node, key=attr, replacement=None):
            value = clean(value)
            if not value or len(value) > 100 or UNSAFE_CUE.search(value) or not any(c.isalnum() for c in value):
                return
            cues.setdefault(value, origin)
            if unsafe or origin == "placeholder" or value in edits:
                return
            raw = target["raw"]
            if len(raw) > 600 or UNSAFE_CUE.search(raw):
                return
            match = re.search(r"\s*/?>$", raw)
            if not match:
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
        if kind == "image":
            figure = ancestor(node, "figure")
            if figure and figure_images[figure["start"]] == 1:
                texts = captions.get(figure["start"], [])
                if len(texts) == 1:
                    cue(texts[0], "figure caption")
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
        if ident and ids[ident] > 1:
            findings[-1]["issue"] = "Duplicate ID. Check label targets before assigning a name."
        elif attrs.get("aria-labelledby"):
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
    """Recompute authorized insertions before comparing both parsed trees."""
    tree = Tree(source)
    fresh = {f["id"]: f for f in _findings(source, tree.nodes)}
    edits = []
    for f in findings:
        if f["id"] not in chosen:
            continue
        current = fresh.get(f["id"])
        value = f["proposal"]
        if (not current or f["offset"] != current["offset"] or value not in current["edits"]
                or f["edits"].get(value) != current["edits"][value]):
            raise ValueError("Stale or unsupported proposal.")
        edits.append(current["edits"][value])
    if len(edits) != len(chosen) or len(set(chosen)) != len(chosen):
        raise ValueError("Unknown edit.")
    out = apply(source, edits)
    expected = {e["target"]: e for e in edits}
    left = BeautifulSoup(source, "html.parser").find_all(True)
    right = BeautifulSoup(out, "html.parser").find_all(True)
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
    # Identical snippets can appear in several locations. Check each surviving
    # offset in the patched file to ensure the right occurrence was resolved.
    remaining = []
    for f in fresh.values():
        if f["id"] not in chosen:
            shift = sum(len(e["insert"]) for e in edits if e["offset"] < f["offset"])
            remaining.append((f["offset"] + shift, f["snippet"]))
    if [(f["offset"], f["snippet"]) for f in scan(out)] != remaining:
        raise ValueError("Unexpected scanner result.")
    return out


def patch(name, source, findings, chosen):
    result = check(source, findings, chosen)
    def lines_of(text):
        return re.findall(r"[^\n]*\n|[^\n]+$", text)
    lines = difflib.unified_diff(lines_of(source), lines_of(result),
                                 "a/" + name, "b/" + name)
    return "".join(s if s.endswith("\n") else s + "\n\\ No newline at end of file\n" for s in lines)
