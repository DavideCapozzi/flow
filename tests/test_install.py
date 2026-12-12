#!/usr/bin/env python3
"""Fixture test for scripts/install.sh on a throwaway CLAUDE_DIR: python3 tests/test_install.py"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install.sh"


class InstallTest(unittest.TestCase):
    def test_install_idempotent_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            claude = t / "claude"
            claude.mkdir()
            original = {"model": "x", "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "other"}]}]}}
            (claude / "settings.json").write_text(json.dumps(original))
            env = {**os.environ, "CLAUDE_DIR": str(claude), "FLOW_DATA": str(t / "data"),
                   "CLAUDE_PROJECTS": str(t / "none")}
            run = lambda *a: subprocess.run(["bash", str(SCRIPT), *a], env=env, capture_output=True, text=True, check=True)

            dry = run("--dry-run").stdout
            self.assertIn('"FLOW_HOME"', dry)
            self.assertFalse((claude / "skills").exists())

            run()
            s = json.loads((claude / "settings.json").read_text())
            self.assertEqual(len(s["hooks"]["UserPromptSubmit"]), 2)
            self.assertIn("session-start", json.dumps(s["hooks"]["SessionStart"]))
            self.assertEqual(s["env"]["FLOW_HOME"], str(SCRIPT.parents[1]))
            for name in ("start", "end", "flow-review"):
                self.assertTrue((claude / "skills" / name / "SKILL.md").is_file())
            self.assertIn("ingested 0 transcripts", run().stdout + "")
            self.assertEqual(json.loads((claude / "settings.json").read_text()), s)  # idempotent

            run("--uninstall")
            self.assertEqual(json.loads((claude / "settings.json").read_text()), original)
            self.assertFalse((claude / "skills" / "start").exists())


if __name__ == "__main__":
    unittest.main()
