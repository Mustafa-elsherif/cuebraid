"""Synthetic fragments for the scanner and exact source insertion gate."""
import copy
from pathlib import Path
import secrets
import shutil
import subprocess
import unittest

import markup


class ParsingSafety(unittest.TestCase):
    def test_unsupported_text_contexts_fail_closed(self):
        for source in ("<plaintext><input>", "<textarea/><input>", "<iframe/><button>"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                markup.scan(source)

    def test_raw_text_is_not_an_embedded_document(self):
        for tag in ("textarea", "title", "iframe", "xmp", "noembed", "noframes", "noscript"):
            with self.subTest(tag=tag):
                source = (f'<{tag} title="Example"><input data-label="Example"></{tag}>'
                          '<button data-label="Save"></button>')
                self.assertEqual([f["kind"] for f in markup.scan(source)], ["button"])

    def test_only_visible_unambiguous_labels_count(self):
        for source in (
            '<label for="other">Phone<input id="phone" data-label="Desk"></label>',
            '<label><select><option>Blue</option></select></label>',
            '<label><textarea>Current value</textarea></label>',
            '<label><input><span hidden>Name</span></label>',
        ):
            with self.subTest(source=source):
                findings = markup.scan(source)
                self.assertEqual(len(findings), 1)
                self.assertFalse(findings[0]["edits"])
        self.assertFalse(markup.scan('<label>Select a color<select><option>Blue</option></select></label>'))
        self.assertFalse(markup.scan('<label for="x">Submit</label><button id="x"></button>'))

    def test_implicit_label_applies_to_first_control_only(self):
        findings = markup.scan('<label>Month<input id="m"><input id="d" data-label="Day"></label>')
        self.assertEqual(len(findings), 1)
        self.assertIn('id="d"', findings[0]["snippet"])
        self.assertFalse(findings[0]["edits"])

    def test_duplicate_id_is_never_trusted_for_explicit_labels(self):
        source = '<label for="x">Name</label><input id="x"><input id="x" data-label="Alias">'
        findings = markup.scan(source)
        self.assertEqual(len(findings), 2)
        self.assertFalse(any(f["edits"] for f in findings))

    def test_ambiguous_or_dynamic_cues_cannot_be_selected(self):
        for source in (
            '<button data-label="Save &#x202E;file"></button>',
            '<button data-label="Save &#x2069;file"></button>',
            '<label>{{ caption }}</label><input id="x">',
            '<label class="${active}">Email</label><input id="x">',
            '<figure><img><figcaption>Diagram {{ n }}</figcaption></figure>',
            '<figure><img><img><figcaption>Two items</figcaption></figure>',
            '<button data-label="&lbrace;&lbrace;action}}"></button>',
            '<input id="x" data-label="City" inert>',
            '<section inert><input data-label="City"></section>',
        ):
            with self.subTest(source=source):
                self.assertFalse(any(f["edits"] for f in markup.scan(source)))


class PatchSafety(unittest.TestCase):
    def test_image_submitter_uses_action_alt_without_overwriting(self):
        source = '<input type="image" src="buy.png" data-label="Buy tickets">'
        findings = markup.scan(source)
        self.assertEqual(findings[0]["kind"], "button")
        findings[0]["proposal"] = "Buy tickets"
        self.assertEqual(markup.check(source, findings, ["F1"]), source[:-1] + ' alt="Buy tickets">')
        self.assertFalse(markup.scan(source[:-1] + ' alt="">')[0]["edits"])

    def test_stale_author_cue_does_not_move_a_label(self):
        source = '<label>Street</label><input id="ship">'
        findings = markup.scan(source)
        findings[0]["proposal"] = "Street"
        with self.assertRaises(ValueError):
            markup.check(source.replace("Street", "Region"), findings, ["F1"])

    def test_rederive_authorized_edits_before_approval(self):
        source = '<button data-label="Save"></button>'
        findings = markup.scan(source)
        findings[0]["proposal"] = "Save"
        altered = copy.deepcopy(findings)
        altered[0]["edits"]["Save"].update(value="Cancel", insert=' aria-label="Cancel"')
        with self.assertRaises(ValueError):
            markup.check(source, altered, ["F1"])
        with self.assertRaises(ValueError):
            markup.check(source, findings, ["F1", "F1"])
        findings[0]["proposal"] = "Absent"
        with self.assertRaises(ValueError):
            markup.check(source, findings, ["F1"])

    def test_git_apply_selected_twin_preserves_utf8_bom_crlf_and_eof(self):
        button = '<button data-label="تأكيد &amp; إرسال"></button>'
        source = "\ufeff" + button + "\r\n" + button
        findings = markup.scan(source)
        findings[1]["proposal"] = "تأكيد & إرسال"
        diff = markup.patch("twin.html", source, findings, ["F2"])
        expected = "\ufeff" + button + "\r\n" + button.replace(
            '"></button>', '" aria-label="تأكيد &amp; إرسال"></button>')
        folder = Path.cwd() / ("test-" + secrets.token_hex(10))
        folder.mkdir()
        self.addCleanup(shutil.rmtree, folder)
        target = folder / "twin.html"
        target.write_bytes(source.encode())
        subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "-"],
                       cwd=folder, check=True, input=diff.encode())
        self.assertEqual(target.read_bytes(), expected.encode())
