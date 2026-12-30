#!/usr/bin/env python3
"""When the independent verifier is due (scripts/verifier.py, ADR 0008): python3 tests/test_verifier.py"""

import contextlib
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flow_hook  # noqa: E402
import verifier  # noqa: E402

START = "2026-01-02T09:00:00Z"


class VerifierTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        for f in ("R/io.R", "tests/test-io.R", "README.md"):
            self.write(f, "old\n")
        self.write("docs/verify.md", "# verify\n- Paths: `R/*.R`, `config/*`\n- Run: x\n")
        self.commit("2026-01-01T09:00:00Z")

    def git(self, *a, **env):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                       capture_output=True, env={**os.environ, **env})

    def commit(self, when):
        self.git("add", "-A")
        self.git("commit", "-qm", "x", GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)

    def write(self, name, text="new\n"):
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def state(self, **kw):
        return verifier.state(self.root, START, **kw)

    def test_nothing_or_other_files_changed_skips(self):
        self.assertEqual(self.state(), ("skip", []))
        self.write("README.md")
        self.write("tests/test-io.R")
        self.assertEqual(self.state(), ("skip", []))

    def test_due_when_a_result_file_changes_uncommitted_new_or_committed(self):
        self.write("R/io.R")
        self.assertEqual(self.state(), ("due", ["R/io.R"]))
        self.write("config/a b/s.yml")  # new file, sub-folder, space in the name
        self.assertEqual(self.state(), ("due", ["R/io.R", "config/a b/s.yml"]))
        self.commit("2026-01-02T10:00:00Z")
        self.assertEqual(self.state(), ("due", ["R/io.R", "config/a b/s.yml"]))
        (self.root / "R" / "io.R").unlink()
        self.assertIn("R/io.R", self.state()[1])

    def test_commit_before_the_session_does_not_count(self):
        self.write("R/io.R")
        self.commit("2026-01-01T12:00:00Z")
        self.assertEqual(self.state(), ("skip", []))

    def test_done_until_a_later_change(self):
        self.write("R/io.R")
        self.write("R/b.R")
        now = dt.datetime.now()
        late = (now + dt.timedelta(minutes=1)).isoformat(timespec="seconds")
        self.assertEqual(self.state(verified=late)[0], "done")
        t = (now + dt.timedelta(minutes=2)).timestamp()
        os.utime(self.root / "R" / "io.R", (t, t))
        self.assertEqual(self.state(verified=late), ("due", ["R/io.R"]))

    def test_no_project_file(self):
        (self.root / "docs" / "verify.md").unlink()
        self.commit("2026-01-01T10:00:00Z")
        self.write("README.md")
        self.write("tests/test-io.R")
        self.assertEqual(self.state()[0], "skip")
        self.write("R/io.R")
        self.assertEqual(self.state(), ("no file", ["R/io.R"]))
        self.assertEqual(self.state(results=False), ("skip", []))  # a tool, or a repo not adopted

    def test_project_file_without_paths_is_said(self):
        self.write("docs/verify.md", "# verify\n")
        self.assertEqual(verifier.text(*self.state()), "verify: docs/verify.md has no Paths: line")

    def test_outside_git_skips(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(verifier.state(d, START), ("skip", []))

    def test_template_has_usable_paths(self):
        t = Path(verifier.__file__).parents[1] / "templates" / "verify.md"
        self.assertTrue(verifier.globs(t.read_text()))

    def test_now_prints_it_and_verified_closes_it(self):
        base = self.root.parent
        folder = base / "tr" / flow_hook.re.sub(r"[^A-Za-z0-9]", "-", str(self.root))
        folder.mkdir(parents=True)
        rows = [{"type": "user", "timestamp": START, "cwd": str(self.root), "message": {"content": "go"}},
                {"type": "assistant", "timestamp": "2026-01-02T09:01:00Z", "cwd": str(self.root), "message": {
                    "model": "m", "content": [], "usage": {"input_tokens": 5, "cache_read_input_tokens": 0}}}]
        (folder / "s1.jsonl").write_text("\n".join(map(json.dumps, rows)))
        self.write("R/io.R")
        os.utime(self.root / "R" / "io.R", (1, 1))  # changed before the verifier ran
        env = {"FLOW_DATA": str(base / "data"), "CLAUDE_PROJECTS": str(base / "tr"), "FLOW_PROJECTS_DIR": str(base),
               "FLOW_PROMPTS_DIR": str(base / "p"), "FLOW_OFFLINE": "1"}

        def cli(*a):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = flow_hook.main([*a, "--cwd", str(self.root)])
            return rc, buf.getvalue()

        with mock.patch.dict(os.environ, env):
            self.assertIn("verify: due (R/io.R)", cli("now")[1])
            self.assertEqual(cli("verified", "latest", "--found", "1", "--kept", "2")[0], 2)
            self.assertEqual(cli("verified", "latest", "--found", "3", "--kept", "2")[0], 0)
            self.assertIn("verify: done", cli("now")[1])
            extra = {}
            flow_hook.load(flow_hook.cfg(), extra)
            self.assertEqual(flow_hook.verifier_line(extra), "verifier: 1 sessions, 3 findings, 2 confirmed")


if __name__ == "__main__":
    unittest.main()
