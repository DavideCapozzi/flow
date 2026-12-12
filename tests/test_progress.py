#!/usr/bin/env python3
"""Fixture test for scripts/progress.py: python3 tests/test_progress.py"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import progress  # noqa: E402

GOOD = {
    "schema": 1, "title": "Demo", "phase": "build", "updated": "2026-12-12",
    "milestones": [{"name": "a", "status": "done", "weight": 3}, {"name": "b", "status": "active", "weight": 1}],
    "next": ["write the parser"],
    "handoff": {"goal": "parser", "done_when": "pytest -q passes", "budget": 25},
    "decisions": [{"id": "Q1", "question": "which threshold?", "options": ["x", "y"], "due": None, "answer": None}],
}


class ProgressTest(unittest.TestCase):
    def test_template_and_good_are_valid(self):
        self.assertEqual(progress.schema_errors(progress.load(ROOT / "templates" / "progress.json")), [])
        self.assertEqual(progress.schema_errors(GOOD), [])
        self.assertEqual(progress.percent(GOOD), 75)
        self.assertEqual(progress.summary(GOOD),
                         "Demo: build, 75% done (updated 2026-12-12); next: write the parser; open decisions: Q1")

    def test_schema_errors(self):
        bad = copy.deepcopy(GOOD)
        bad["milestones"][1]["status"] = "doing"
        bad["handoff"]["budget"] = "many"
        bad["decisions"][0]["answer"] = "z"
        bad["next"] = ["n"] * 6
        errs = progress.schema_errors(bad)
        self.assertEqual(len(errs), 4, errs)

    def test_privacy(self):
        p = copy.deepcopy(GOOD)
        p["next"] = ["rerun on GSE123456 from /home/someone/data"]
        hits = progress.privacy_hits(p, progress.BUILTIN)
        self.assertEqual(sorted(w for _, w in hits), ["dataset accession (unpublished use?)", "home path"])
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "progress.json"
            f.write_text(json.dumps(p))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc_private = progress.main(["check", str(f)])
                rc_public = progress.main(["check", str(f), "--public"])
            self.assertEqual((rc_private, rc_public), (0, 1))
            self.assertNotIn("GSE123456", out.getvalue())  # hits never echo the matched text


if __name__ == "__main__":
    unittest.main()
