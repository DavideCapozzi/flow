#!/usr/bin/env python3
"""Fixture test for scripts/flow_hook.py: python3 tests/test_flow_hook.py"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flow_hook  # noqa: E402

TODAY = date.today().isoformat()
OLD = (date.today() - timedelta(days=40)).isoformat()


def rows(day, cwd, ctx, tools, first="go"):
    out = [{"type": "user", "timestamp": f"{day}T09:00:00Z", "cwd": cwd, "message": {"content": first}}]
    for i, c in enumerate(ctx):
        content = [{"type": "tool_use", "id": f"t{i}_{j}"} for j in range(tools if i == 0 else 0)]
        out.append({"type": "assistant", "timestamp": f"{day}T09:0{i + 1}:00Z", "cwd": cwd,
                    "message": {"model": "claude-opus-5-5", "content": content,
                                "usage": {"input_tokens": c, "cache_read_input_tokens": 0}}})
    return out


class FlowHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.projects, self.cwd = t / "projects", t / "projects" / "demo"
        (self.cwd / "_agent").mkdir(parents=True)
        (self.cwd / "_agent" / "NEXT_SESSION.md").write_text("Done when: tests pass\n")
        prompts = self.projects / "prompts"
        prompts.mkdir()
        (prompts / "demo_v2.md").write_text("Goal: x\nBudget: 5 tool calls\n")
        root = t / "transcripts"
        self.folder = root / flow_hook.re.sub(r"[^A-Za-z0-9]", "-", str(self.cwd))
        self.folder.mkdir(parents=True)
        cwd = str(self.cwd)
        (self.folder / "old.jsonl").write_text("\n".join(map(json.dumps, rows(OLD, cwd, [5000], 1))))
        (self.folder / "prev.jsonl").write_text("\n".join(map(json.dumps, rows(
            TODAY, cwd, [20_000, 260_000], 12, first="esegui ~/projects/prompts/demo_v2.md"))))
        (self.folder / "cur.jsonl").write_text("\n".join(map(json.dumps, rows(TODAY, cwd, [270_000], 0))))
        os.utime(self.folder / "old.jsonl", (0, 0))  # mtime 1970: outside the ingest window
        self.env = {"FLOW_DATA": str(t / "data"), "CLAUDE_PROJECTS": str(root), "FLOW_PROJECTS_DIR": str(self.projects),
                    "FLOW_PROMPTS_DIR": str(prompts), "FLOW_CTX_LIMIT": "250000", "FLOW_OFFLINE": "1"}
        self.saved = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def run_cli(self, argv, stdin=None):
        buf = io.StringIO()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(json.dumps(stdin) if stdin is not None else "")
        try:
            with contextlib.redirect_stdout(buf):
                rc = flow_hook.main(argv)
        finally:
            sys.stdin = old_stdin
        return rc, buf.getvalue()

    def test_loop(self):
        payload = {"session_id": "cur", "cwd": str(self.cwd), "source": "startup",
                   "transcript_path": str(self.folder / "cur.jsonl")}
        rc, out = self.run_cli(["session-start"], payload)
        self.assertEqual(rc, 0)
        lines = out.splitlines()
        self.assertEqual(len(lines), 2, out)
        self.assertNotIn("AskUserQuestion", out)  # the verdict is judged in /end, never asked at start
        self.assertIn("last session in demo", lines[0])
        self.assertIn("12 tool calls, context at end 260k, closed: no, done-when: not recorded", lines[0])
        self.assertIn("_agent/NEXT_SESSION.md", lines[1])
        _, again = self.run_cli(["session-start"], {**payload, "source": "compact"})
        self.assertEqual(again, "")

        _, out = self.run_cli(["prompt"], payload)
        self.assertIn("context 270k >= 250k", out)
        os.environ["FLOW_CTX_LIMIT"] = "300000"
        _, out = self.run_cli(["prompt"], payload)
        self.assertEqual(out, "")
        os.environ["FLOW_CTX_LIMIT"] = "250000"

        ended = rows(TODAY, str(self.cwd), [20_000, 30_000], 12)  # closed with /end, verdict not yet written
        ended.insert(1, {"type": "user", "timestamp": f"{TODAY}T09:00:30Z", "cwd": str(self.cwd),
                         "message": {"content": "<command-name>/end</command-name>"}})
        (self.folder / "ended.jsonl").write_text("\n".join(json.dumps(r).replace("T09:", "T10:") for r in ended))
        _, out = self.run_cli(["session-start"], payload)
        self.assertIn("closed: end", out)  # flow's own /end counts as a close
        (self.folder / "ended.jsonl").unlink()
        flow_hook.store_file(flow_hook.cfg()).unlink()

        self.run_cli(["verdict", "prev", "no", "--note", "scope too wide", "--cwd", str(self.cwd)])
        _, out = self.run_cli(["session-start"], payload)
        self.assertIn("done-when: no", out)
        self.assertNotIn("AskUserQuestion", out)

        self.run_cli(["verdict", "prev", "partial", "--cwd", str(self.cwd)])  # last verdict wins
        (self.folder / "p2.jsonl").write_text("\n".join(map(json.dumps, rows(
            TODAY, str(self.cwd), [100_000], 3, first="run prompts/demo_v2.md"))))
        self.run_cli(["verdict", "p2", "no", "--cwd", str(self.cwd)])
        _, rep = self.run_cli(["report", "--days", "14"])
        line = next(x for x in rep.splitlines() if "\tn 2\t" in x and x.split("\t")[0].endswith("demo"))
        self.assertTrue(line.startswith("REVIEW demo"), rep)
        self.assertIn("verdicts 2 (yes 0, partial 1, no 1)", line)
        self.assertIn("over budget 1/2", line)
        self.assertIn("done 0% < 70%", line)
        self.assertIn("scope too wide", rep)
        self.assertIn("\tby check 0\tctx end > limit 50%", line)  # prev ended at 260k, p2 at 100k
        self.assertIn("from _agent/prompts 0", rep.splitlines()[0])
        self.assertNotIn("old", [x.split("\t")[0] for x in rep.splitlines()])

    def test_progress_and_hosts(self):
        (self.cwd / "progress.json").write_text(json.dumps({
            "schema": 1, "title": "Demo", "phase": "build", "updated": TODAY,
            "milestones": [{"name": "a", "status": "done"}, {"name": "b", "status": "todo"}],
            "next": ["step one"], "handoff": {"goal": "g", "done_when": "ls x", "budget": 9}, "decisions": []}))
        other = Path(self.env["FLOW_DATA"]) / "records-workstation.jsonl"
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(json.dumps({"type": "session", "session": "ws1", "repo": "demo", "host": "workstation",
                                     "end": f"{TODAY}T23:00:00Z", "tools": 3, "ctx_end": 50_000}) + "\n")
        payload = {"session_id": "cur", "cwd": str(self.cwd), "source": "startup"}
        _, out = self.run_cli(["session-start"], payload)
        self.assertIn("last session in demo (" + TODAY + ", workstation): 3 tool calls", out)
        self.assertIn("[flow] Demo: build, 50% done", out)
        self.assertNotIn("NEXT_SESSION", out)  # progress.json wins over the legacy handoff
        own = Path(self.env["FLOW_DATA"]) / f"records-{flow_hook.HOST}.jsonl"
        self.assertTrue(own.is_file())
        _, rep = self.run_cli(["report", "--days", "14"])
        self.assertIn("workstation 1", rep.splitlines()[0])

    def test_remote_lines_parallel_deadline(self):
        bin_ = Path(self.tmp.name) / "bin"
        bin_.mkdir()
        (bin_ / "git").write_text('#!/bin/sh\ncase "$*" in *fetch*) exec sleep 5;; *rev-list*) echo "2 1";; esac\n')
        (bin_ / "gh").write_text('#!/bin/sh\nexec sleep 5\n')
        for f in bin_.iterdir():
            f.chmod(0o755)
        old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{bin_}:{old_path}"
        try:
            t0 = flow_hook.time.monotonic()
            out = flow_hook.remote_lines(str(self.cwd), deadline=1.0)
            elapsed = flow_hook.time.monotonic() - t0
            self.assertLess(elapsed, 2.0)  # fetch and gh run in parallel and are killed at the deadline
            self.assertTrue(any("1 commit(s) ahead" in x for x in out), out)
            self.assertTrue(any("2 local commit(s)" in x for x in out), out)
            (bin_ / "gh").write_text("#!/bin/sh\necho '[{\"number\": 7, \"title\": \"Q1\"}]'\n")
            out = flow_hook.remote_lines(str(self.cwd), deadline=1.0)
            self.assertTrue(any("#7 Q1" in x for x in out), out)
        finally:
            os.environ["PATH"] = old_path

    def test_budget(self):
        now = flow_hook.time.time()
        os.utime(self.folder / "cur.jsonl", (now + 60, now + 60))  # the running session is the newest: excluded
        _, out = self.run_cli(["budget", "--cwd", str(self.cwd)])
        self.assertIn("1 sessions in all repos", out)  # fewer than 3 in the repo: falls back to all repos
        for name, n in (("a", 20), ("b", 30), ("c", 40)):
            (self.folder / f"{name}.jsonl").write_text("\n".join(map(json.dumps, rows(TODAY, str(self.cwd), [50_000], n))))
        rc, out = self.run_cli(["budget", "--cwd", str(self.cwd)])
        self.assertEqual(rc, 0)
        self.assertIn("budget suggestion: 25 tool calls (median of 4 sessions in demo", out)
        self.assertIn("used 2.4x their budget (1/1 over)", out)  # prev: 12 calls on a budget of 5
        self.run_cli(["verdict", "a", "yes", "--by", "check", "--cwd", str(self.cwd)])
        _, verdicts, _ = flow_hook.load(flow_hook.cfg())
        self.assertEqual(verdicts["a"]["by"], "check")

    def test_hook_never_fails(self):
        rc, out = self.run_cli(["prompt"], {"transcript_path": "/nonexistent"})
        self.assertEqual((rc, out), (0, ""))
        sys_stdin = sys.stdin
        sys.stdin = io.StringIO("not json")
        try:
            with contextlib.redirect_stdout(io.StringIO()) as buf:
                rc = flow_hook.main(["session-start"])
        finally:
            sys.stdin = sys_stdin
        self.assertEqual(rc, 0)
        self.assertIn("hook error", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
