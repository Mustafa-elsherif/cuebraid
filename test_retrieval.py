"""Regression tests use development queries and structural invariants only."""
import json
import unittest

import numpy as np

from eval_search import check_splits, metrics, ranked_ids, transpose
from gpu_eval import pack
from guidance import NOTES
from retrieval import FAMILIES, index, search, tokenize, unit


class SearchTests(unittest.TestCase):
    def test_experiment_protocol(self):
        check_splits()
        self.assertEqual(transpose("aa bbbb"), "aa bbbb")
        self.assertEqual(transpose("an open label!"), "an open lbael!")
        self.assertEqual(transpose("حروف"), "حورف")
        self.assertEqual(metrics([1, 2, float("inf")]), [1 / 3, 2 / 3, .5])
        self.assertEqual(ranked_ids(np.array([0., 1., 1., -1.])), ["ARIA14", "ARIA16"])

    def test_batched_features_match_serving_encoder(self):
        encoder = index().encoder
        queries = ["", "état", "…", "رابط بلا نص", "save save", ""]
        indices, offsets, weights = pack(encoder, queries)
        self.assertEqual(len(offsets), len(queries) + 1)
        self.assertEqual(len(indices), len(weights))
        self.assertEqual(offsets[-1], len(indices))
        vectors = encoder.matrix[indices] * np.array(weights)[:, None]
        for i, query in enumerate(queries):
            raw = vectors[offsets[i]:offsets[i + 1]].sum(axis=0, keepdims=True)
            np.testing.assert_allclose(unit(raw)[0][0], encoder.encode(query), atol=1e-10)

    def test_catalog(self):
        self.assertEqual(len({n.id for n in NOTES}), len(NOTES))
        for n in NOTES:
            self.assertTrue(n.url.startswith("https://www.w3.org/WAI/"))
        for kind in FAMILIES:
            hits = search("", kind)
            self.assertTrue(hits)
            self.assertTrue(json.loads(json.dumps(hits)))
            for h in hits:
                self.assertEqual(set(h), {"id", "title", "url", "text", "score"})
                self.assertIn(h["id"], {note.id for note in NOTES})
            scores = [h["score"] for h in hits]
            self.assertEqual(scores, sorted(scores, reverse=True))

    def test_learning(self):
        idx = index()
        self.assertLess(idx.encoder.loss[-1], idx.encoder.loss[0])
        self.assertTrue(np.allclose(np.linalg.norm(idx.encoder.docs, axis=1), 1))
        # One training paraphrase does not share words with the English summary.
        text = "enlace vacío"
        self.assertFalse(idx.rank(text, "link", "bm25").any())
        i = int(idx.rank(text, "link", "dense").argmax())
        self.assertEqual(NOTES[i].id, "H30")
        self.assertEqual(tokenize("État"), ["etat"])

    def test_structure_and_limits(self):
        self.assertEqual(search("", "unknown"), [])
        self.assertEqual(search("x", "button", 0), [])
        with self.assertRaises(ValueError):
            search("", "button", -1)
        self.assertEqual(search("input type=image", "button", 1)[0]["id"], "H36")
        self.assertNotIn("H36", [h["id"] for h in search("save", "button", 20)])
        self.assertEqual([h["id"] for h in search("button link", "frame")], ["H64"])
        self.assertNotIn("H36", [h["id"] for h in search("submit image", "image", 20)])
        self.assertEqual(search("x" * 1024, "select"), search("x" * 1200 + "submit", "select"))

    def test_guidance_for_missing_names(self):
        for kind, expected in [("input", "H44"), ("button", "APG-button"), ("frame", "H64"),
                               ("image", "H37"), ("link", "H30"), ("select", "H44"),
                               ("textarea", "H44")]:
            self.assertIn(expected, [h["id"] for h in search("missing name", kind)])
