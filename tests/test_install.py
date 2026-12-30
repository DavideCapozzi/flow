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
            pre, = s["hooks"]["PreToolUse"]
            self.assertEqual(pre["matcher"], "Bash")
            stop = '{"tool_input": {"command": "find / -name x"}}'
            sh = lambda cmd: subprocess.run(["sh", "-c", cmd], input=stop, capture_output=True, text=True)
            self.assertIn('"deny"', sh(pre["hooks"][0]["command"]).stdout)
            gone = sh(pre["hooks"][0]["command"].replace("guard.py", "missing.py"))
            self.assertEqual((gone.returncode, gone.stdout), (0, ""))  # a missing script blocks nothing
            self.assertEqual(s["env"]["FLOW_HOME"], str(SCRIPT.parents[1]))
            for name in ("start", "end", "flow-review", "next-prompt"):
                self.assertTrue((claude / "skills" / name / "SKILL.md").is_file())
            self.assertIn("ingested 0 transcripts", run().stdout + "")
            self.assertEqual(json.loads((claude / "settings.json").read_text()), s)  # idempotent

            run("--uninstall")
            self.assertEqual(json.loads((claude / "settings.json").read_text()), original)
            self.assertFalse((claude / "skills" / "start").exists())

    def test_data_dir_moves_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "claude").mkdir()
            (t / "old").mkdir()
            (t / "flow-data").mkdir()
            (t / "old" / "records.jsonl").write_text('{"type": "note", "text": "x", "ts": "2026-12-12"}\n')
            env = {**os.environ, "CLAUDE_DIR": str(t / "claude"), "FLOW_DATA": str(t / "old"),
                   "CLAUDE_PROJECTS": str(t / "none")}
            subprocess.run(["bash", str(SCRIPT), "--data", str(t / "flow-data")], env=env, check=True,
                           capture_output=True)
            s = json.loads((t / "claude" / "settings.json").read_text())
            self.assertEqual(s["env"]["FLOW_DATA"], str(t / "flow-data"))
            self.assertEqual([p.name.startswith("records-") for p in (t / "flow-data").iterdir()], [True])
            self.assertEqual(list((t / "old").iterdir()), [])

    def test_init_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "demo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            env = {**os.environ, "FLOW_OFFLINE": "1"}
            init = SCRIPT.parent / "init.sh"
            out = subprocess.run(["bash", str(init), str(repo)], env=env, capture_output=True, text=True, check=True).stdout
            self.assertIn("created progress.json", out)
            self.assertIn("progress.json: OK", out)
            p = json.loads((repo / "progress.json").read_text())
            self.assertEqual(p["title"], "demo")
            again = subprocess.run(["bash", str(init), str(repo)], env=env, capture_output=True, text=True, check=True).stdout
            self.assertNotIn("created", again)
            self.assertEqual((repo / ".gitignore").read_text(), "_agent/\n")


if __name__ == "__main__":
    unittest.main()
