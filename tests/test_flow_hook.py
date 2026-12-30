#!/usr/bin/env python3
"""Fixture test for scripts/flow_hook.py: python3 tests/test_flow_hook.py"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flow_hook  # noqa: E402

TODAY = date.today().isoformat()
OLD = (date.today() - timedelta(days=40)).isoformat()


def rows(day, cwd, ctx, tools, first="go", edits=(), hour="09"):
    out = [{"type": "user", "timestamp": f"{day}T{hour}:00:00Z", "cwd": cwd, "message": {"content": first}}]
    for i, c in enumerate(ctx):
        content = [{"type": "tool_use", "id": f"t{i}_{j}"} for j in range(tools if i == 0 else 0)]
        content += [{"type": "tool_use", "id": f"e{i}_{j}", "name": "Edit", "input": {"file_path": f"{cwd}/{f}"}}
                    for j, f in enumerate(edits if i == 0 else ())]
        out.append({"type": "assistant", "timestamp": f"{day}T{hour}:0{i + 1}:00Z", "cwd": cwd,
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

    @mock.patch.object(flow_hook, "LIVE_H", 48)  # the fixtures are from today: live at any hour the test runs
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
        self.assertIn("context 270k >= 150k: close the current step", out)  # soft level
        os.environ["FLOW_CTX_SOFT"] = "280000"
        _, out = self.run_cli(["prompt"], payload)
        self.assertEqual(out, "")
        os.environ["FLOW_CTX_LIMIT"] = "250000"
        os.environ.pop("FLOW_CTX_SOFT")

        ended = rows(TODAY, str(self.cwd), [20_000, 30_000], 12)  # closed with /end, verdict not yet written
        ended.insert(1, {"type": "user", "timestamp": f"{TODAY}T09:00:30Z", "cwd": str(self.cwd),
                         "message": {"content": "<command-name>/end</command-name>"}})
        (self.folder / "ended.jsonl").write_text("\n".join(json.dumps(r).replace("T09:", "T10:") for r in ended))
        _, out = self.run_cli(["session-start"], payload)
        self.assertIn("closed: end", out)  # flow's own /end counts as a close
        (self.folder / "ended.jsonl").unlink()
        flow_hook.store_file(flow_hook.cfg()).unlink()
        self.write_progress()  # from here on the repo is adopted: its sessions get REVIEW flags

        self.run_cli(["verdict", "prev", "no", "--note", "scope too wide", "--cwd", str(self.cwd)])
        _, out = self.run_cli(["session-start"], payload)
        self.assertIn("done-when: no", out)
        self.assertNotIn("AskUserQuestion", out)

        self.run_cli(["verdict", "prev", "yes", "--cwd", str(self.cwd)])  # last verdict wins
        (self.folder / "p2.jsonl").write_text("\n".join(map(json.dumps, rows(
            TODAY, str(self.cwd), [100_000], 3, first="run prompts/demo_v2.md"))))
        self.run_cli(["verdict", "p2", "no", "--cwd", str(self.cwd)])
        _, rep = self.run_cli(["report", "--days", "14"])
        line = next(x for x in rep.splitlines() if "\tn 2\t" in x and x.split("\t")[0].endswith("demo"))
        self.assertTrue(line.startswith("REVIEW demo"), rep)
        self.assertIn("verdicts 2 (yes 1, no 1)", line)
        self.assertNotIn("budget", line)  # the budget is an estimate, never a threshold
        self.assertIn("done 50% < 70%", line)
        self.assertIn("\tcommitted 0/0\treworked 0/0", line)
        self.assertEqual([x for x in rep.splitlines() if x.startswith("## ") and x[3:8] in ("adopt", "other")],
                         ["## adopted (3 sessions; REVIEW flags)", "## other (0 sessions; no flags: not in the loop)"])
        self.assertIn("scope too wide", rep)
        self.assertIn("\tby check 2\tctx end > limit 50%", line)  # prev ended at 260k, p2 at 100k
        self.assertIn("from _agent/prompts 0", rep.splitlines()[0])
        self.assertNotIn("old", [x.split("\t")[0] for x in rep.splitlines()])

    def write_progress(self):
        (self.cwd / "progress.json").write_text(json.dumps({
            "schema": 1, "title": "Demo", "phase": "build", "updated": TODAY,
            "milestones": [{"name": "a", "status": "done"}, {"name": "b", "status": "todo"}],
            "next": ["step one"], "handoff": {"goal": "g", "done_when": "ls x", "budget": 9}, "decisions": []}))

    def test_progress_and_hosts(self):
        self.write_progress()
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
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):  # the check says yes or no
            self.run_cli(["verdict", "a", "partial", "--cwd", str(self.cwd)])
        _, verdicts, _ = flow_hook.load(flow_hook.cfg())
        self.assertEqual(verdicts["a"]["by"], "check")

    def git(self, *args, when=None):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        if when:
            env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        subprocess.run(["git", "-C", str(self.cwd), *args], check=True, capture_output=True, env=env)

    def test_outcome_rules(self):
        s = {"files": ["a.py", "b.py"], "start": "2026-01-01T09:00:00Z", "end": "2026-01-01T10:00:00Z"}
        end = flow_hook.ts_of(s["end"])
        hour = 3600
        o = flow_hook.outcome_of(s, None, [(end + 5 * hour, {"b.py"})], end + 6 * hour)
        self.assertEqual(o, {"committed": True, "reworked": "pending"})
        o = flow_hook.outcome_of(s, {"files": ["c.py"]}, [(end + 50 * hour, {"a.py"})], end + 60 * hour)
        self.assertEqual(o, {"committed": False, "reworked": False})  # commit after 48 h; no shared file
        o = flow_hook.outcome_of(s, {"files": ["a.py"], "fix_ask": True}, [], end + hour)
        self.assertEqual(o, {"committed": "pending", "reworked": True})  # window still open
        o = flow_hook.outcome_of(s, {"files": ["a.py"], "fix_ask": None}, None, end + 99 * hour)
        self.assertEqual(o, {"committed": "pending", "reworked": None})  # git failed; undecidable is null
        bash = {**s, "files": []}  # wrote only through Bash: no edited files known
        self.assertEqual(flow_hook.outcome_of(bash, None, [], end), {"committed": "pending", "reworked": "pending"})
        far = end + 99 * hour
        n = {"files": [], "start": "2026-01-01T12:00:00Z", "end": "2026-01-01T13:00:00Z", "fix_ask": True}
        self.assertEqual(flow_hook.outcome_of(bash, n, [], far), {"committed": None, "reworked": None})
        mine, theirs = (end + hour, {"a.py", "progress.json"}), (end + 4 * hour, {"a.py"})
        self.assertEqual(flow_hook.outcome_of(bash, n, [mine, theirs], far), {"committed": True, "reworked": True})
        only_state = (end + 4 * hour, {"c.py", "progress.json"})  # the shared state file is not rework
        self.assertEqual(flow_hook.outcome_of(bash, n, [mine, only_state], far), {"committed": True, "reworked": False})
        self.assertEqual(flow_hook.outcome_of(bash, n, [mine], end + 5 * hour)["reworked"], "pending")
        self.assertIs(flow_hook.outcome_of(bash, {**n, "fix_ask": False}, [mine], end + 5 * hour)["reworked"], False)
        self.assertIsNone(flow_hook.outcome_of(bash, n, [theirs], far)["committed"])  # that commit is the next session's

    def test_handoff_ref(self):
        def ref(first, *calls):
            f = Path(self.tmp.name) / "ref.jsonl"
            use = [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp} for i, (name, inp) in enumerate(calls)]
            f.write_text("\n".join(map(json.dumps, [
                {"type": "user", "timestamp": f"{TODAY}T09:00:00Z", "cwd": str(self.cwd), "message": {"content": first}},
                {"type": "assistant", "timestamp": f"{TODAY}T09:01:00Z", "message": {"content": use}}])))
            s = flow_hook.measure.parse_session(f, self.projects)
            return s["start_ref"], s["ref_from"]
        start, read = "<command-name>/start</command-name>", ("Bash", {"command": "cat a.json _agent/prompts/x_v2.md"})
        self.assertEqual(ref(start, ("Bash", {"command": "ls _agent/prompts/"}), read), ("_agent/prompts/x_v2.md", "handoff"))
        self.assertEqual(ref(start, *[("Bash", {"command": "ls"})] * 12, read), ("", ""))  # read late: not the handoff
        self.assertEqual(ref(start, ("Write", {"file_path": "_agent/prompts/y_v1.md"})), ("", ""))  # written, not read
        self.assertEqual(ref("add a plot", read), ("", ""))
        self.assertEqual(ref("esegui prompts/demo_v2.md", read), ("prompts/demo_v2.md", "typed"))

    def test_subagent_warning(self):
        os.utime(self.folder / "prev.jsonl", (2e9, 2e9))
        os.environ["FLOW_CTX_LIMIT"], os.environ["FLOW_CTX_SOFT"] = "900000", "900000"
        self.addCleanup(os.environ.pop, "FLOW_CTX_SOFT", None)
        sub, payload = self.folder / "prev" / "subagents", {"transcript_path": str(self.folder / "prev.jsonl")}
        sub.mkdir(parents=True)
        for i in range(4):
            self.assertEqual(self.run_cli(["prompt"], payload)[1], "")  # silent with 0 to 3
            (sub / f"agent-{i}.jsonl").write_text("{}\n")
        self.assertIn("4 subagents in this session, above 3", self.run_cli(["prompt"], payload)[1])

    def test_fix_ask(self):
        cases = {("<command-name>/start</command-name>", "ok, now fix the broken test"): True,
                 ("esegui ~/projects/prompts/demo_v2.md",): None, ("add a plot of x",): False,
                 ("<command-name>/start</command-name>", "correggi il grafico"): True}
        for prompts, want in cases.items():
            f = Path(self.tmp.name) / "fx.jsonl"
            f.write_text("\n".join(json.dumps({"type": "user", "timestamp": f"{TODAY}T09:00:0{i}Z", "cwd": str(self.cwd),
                                               "message": {"content": x}}) for i, x in enumerate(prompts)))
            self.assertIs(flow_hook.measure.parse_session(f, self.projects)["fix_ask"], want, prompts)

    def test_retro_smooth_skip(self):
        s = {"interrupts": 0, "corrections": 0}
        self.assertEqual(flow_hook.retro_due(s, {"verdict": "yes"}, {"units": [{}, {}], "done": 2}), [])
        self.assertEqual(flow_hook.retro_due(s, None, {"units": [{}]}), [])  # done not recorded: undecidable
        self.assertEqual(flow_hook.retro_text([]), "retro: skip")

    def test_retro_interrupt_due(self):
        why = flow_hook.retro_due({"interrupts": 2, "corrections": 0})
        self.assertEqual(flow_hook.retro_text(why), "retro: due (interrupts 2)")

    def test_retro_correction_due(self):
        f = Path(self.tmp.name) / "fx.jsonl"
        texts = ("<command-name>/start</command-name>", "go on", "add a plot",
                 "<system-reminder>a broken hook</system-reminder>ok", "no, the axis is wrong")
        f.write_text("\n".join(json.dumps({"type": "user", "timestamp": f"{TODAY}T09:00:0{i}Z", "cwd": str(self.cwd),
                                           "message": {"content": x}}) for i, x in enumerate(texts)))
        s = flow_hook.measure.parse_session(f, self.projects)
        self.assertEqual(s["corrections"], 1)  # the 5th prompt counts (past the 3 of fix_ask); reminders do not
        self.assertEqual(flow_hook.retro_due(s), ["corrections 1"])

    def test_retro_verdict_no_and_units_due(self):
        s = {"interrupts": 0, "corrections": 0}
        self.assertEqual(flow_hook.retro_due(s, {"verdict": "no"}), ["verdict no"])
        self.assertEqual(flow_hook.retro_due(s, None, {"units": [{}, {}], "done": 1}), ["units done 1/2"])

    def test_retro_now_and_lessons_report(self):
        self.write_progress()
        os.utime(self.folder / "cur.jsonl", (2e9, 2e9))  # newest transcript = latest
        self.run_cli(["verdict", "latest", "no", "--cwd", str(self.cwd)])
        _, out = self.run_cli(["now", "--cwd", str(self.cwd)])
        self.assertIn("corrections 0 · retro: due (verdict no)", out)
        for text in ("lesson: applied check: a test for x", "lesson: skipped pointer: y", "lesson: skipped note: z",
                     "lesson: skipped rule: w"):
            self.run_cli(["note", text, "--cwd", str(self.cwd)])
        _, rep = self.run_cli(["report", "--days", "14"])
        i = rep.splitlines().index("## lessons (retro at /end; applied >= 30% of candidates)")
        line = rep.splitlines()[i + 1]
        self.assertTrue(line.startswith("REVIEW retro due 1/2 sessions\tretros 1\tcandidates 4\tapplied 1 (25%)"), line)
        self.assertIn("by destination check 1/1, note 0/1, pointer 0/1, rule 0/1\t[applied 25% < 30%]", line)

    def test_committed_and_reworked_at_start(self):
        day = (date.today() - timedelta(days=1)).isoformat()  # the next session is over, its commit window open
        self.git("init", "-q")
        (self.cwd / "a.py").write_text("x\n")
        self.git("add", "a.py")
        self.git("commit", "-qm", "a", when=f"{day}T11:00:00Z")  # after "work" (09:00), within 48 h
        for f in ("prev", "cur"):
            (self.folder / f"{f}.jsonl").unlink()
        cwd = str(self.cwd)
        (self.folder / "work.jsonl").write_text("\n".join(map(json.dumps, rows(day, cwd, [9000], 2, edits=["a.py"]))))
        (self.folder / "redo.jsonl").write_text("\n".join(map(json.dumps, rows(
            day, cwd, [9000], 1, first="the plot is wrong, fix it", edits=["a.py"], hour="12"))))
        _, out = self.run_cli(["session-start"], {"session_id": "cur", "cwd": cwd, "source": "startup"})
        extra = {}
        flow_hook.load(flow_hook.cfg(), extra)
        self.assertEqual(extra["outcome"]["work"], {"committed": True, "reworked": True, "rule": 2})
        with flow_hook.store_file(flow_hook.cfg()).open("a") as fh:  # settled by the old rule: settled again
            fh.write(json.dumps({"type": "outcome", "session": "work", "committed": None, "reworked": None, "rule": 1}) + "\n")
        self.run_cli(["session-start"], {"session_id": "cur", "cwd": cwd, "source": "startup"})
        flow_hook.load(flow_hook.cfg(), extra)
        self.assertEqual(extra["outcome"]["work"], {"committed": True, "reworked": True, "rule": 2})
        self.assertNotIn("committed", extra["outcome"].get("redo", {}))  # no commit yet, window open: pending
        _, rep = self.run_cli(["report", "--days", "14"])
        self.assertIn("\tcommitted 1/1\treworked 1/1", rep)

    def test_report_settles_and_ignores_old_rule(self):
        day = (date.today() - timedelta(days=3)).isoformat()
        self.git("init", "-q")
        (self.cwd / "a.py").write_text("x\n")
        self.git("add", "a.py")
        self.git("commit", "-qm", "a", when=f"{day}T09:30:00Z")
        self.write_progress()
        for f in ("prev", "cur"):
            (self.folder / f"{f}.jsonl").unlink()
        cwd = str(self.cwd)
        (self.folder / "work.jsonl").write_text("\n".join(map(json.dumps, rows(day, cwd, [9000], 2, edits=["a.py"]))))
        (self.folder / "redo.jsonl").write_text("\n".join(map(json.dumps, rows(
            day, cwd, [9000], 1, first="the plot is wrong, fix it", edits=["a.py"], hour="12"))))
        gone = str(self.projects / "gone")  # adopted, but its folder is not on this machine: cannot be settled again
        c = flow_hook.cfg()
        flow_hook.append(c, [
            {"type": "session", "session": "away", "repo": "gone", "cwd": gone, "adopted": True, "tools": 1, "ctx_end": 9000,
             "start": f"{day}T09:00:00Z", "end": f"{day}T10:00:00Z"},
            {"type": "outcome", "session": "away", "committed": False, "reworked": False},
            {"type": "outcome", "session": "work", "committed": False, "reworked": False}])  # both by rule 1
        _, rep = self.run_cli(["report", "--days", "14"])
        line = {x.split("\t")[0]: x for x in rep.splitlines()}
        self.assertIn("\tcommitted 1/2\treworked 1/1", line["demo"])
        self.assertIn("\tcommitted 0/0\treworked 0/0", line["gone"])
        self.assertIn("outcomes by an older rule, counted as unknown: 1 session (gone 1)", rep)

    def test_reworked_waits_for_a_live_next_session(self):
        now = flow_hook.time.time()
        iso = lambda t: flow_hook.dt.datetime.fromtimestamp(t, flow_hook.dt.timezone.utc).isoformat()  # noqa: E731
        work = {"start": iso(now - 7200), "end": iso(now - 5400), "files": ["a.py"]}
        nxt = {"start": iso(now - 3000), "end": iso(now - 60), "files": ["a.py"], "fix_ask": False}
        self.assertEqual(flow_hook.outcome_of(work, nxt, [], now)["reworked"], "pending")
        nxt["end"] = iso(now - 2 * 3600)
        self.assertIs(flow_hook.outcome_of(work, nxt, [], now)["reworked"], False)

    def test_version_log_and_report(self):
        self.write_progress()
        flow_hook.FLOW_ROOT, saved = self.cwd, flow_hook.FLOW_ROOT
        payload = {"session_id": "cur", "cwd": str(self.cwd), "source": "startup"}
        try:
            for v in ("3.6", "3.6", "3.7"):  # logged once per change, not at every start
                (self.cwd / "flow.md").write_text(f"# flow — rules (v{v}, {TODAY})\n")
                self.run_cli(["session-start"], payload)
            (self.cwd / "flow.md").unlink()  # unreadable: nothing logged, the hook goes on
            self.run_cli(["session-start"], payload)
        finally:
            flow_hook.FLOW_ROOT = saved
        extra = {}
        flow_hook.load(flow_hook.cfg(), extra)
        self.assertEqual([r["version"] for r in extra["version"]], ["3.6", "3.7"])
        log = [{"version": "1.0", "ts": "2026-12-01T10:00:00Z", "host": "a"}, {"version": "1.1", "ts": "2026-12-02T10:00:00Z", "host": "a"},
               {"version": "9.9", "ts": "2026-12-01T00:00:00Z", "host": "b"}]
        at = lambda start, host="a": flow_hook.version_of({"start": start, "host": host}, log)  # noqa: E731
        self.assertEqual(at("2026-12-02T09:59:00.000Z"), "1.0")  # started before the change: the old rules
        self.assertEqual(at("2026-12-02T10:01:00.000Z"), "1.1")
        self.assertIsNone(at("2026-11-30T10:00:00.000Z"))
        self.assertEqual(at("2026-12-03T10:00:00.000Z", "b"), "9.9")  # each machine has its own log
        self.assertEqual(flow_hook.latest_version([dict(log[0], version="1.2"), dict(log[0], version="1.3")], "a"), "1.3")  # a tie
        flow_hook.append(flow_hook.cfg(), [{"type": "version", "version": "3.5", "ts": f"{TODAY}T08:59:59Z", "host": flow_hook.HOST}])
        _, rep = self.run_cli(["report", "--days", "14"])
        lines = rep.splitlines()
        i = lines.index("### by flow version (live when the session started; before/after, not a controlled test)")
        self.assertTrue(lines[i + 1].startswith("v3.5\tn 2\t"), lines[i + 1])

    def test_candidate_filter(self):
        c = flow_hook.cfg()
        flow_hook.append(c, [{"type": "note", "session": s, "ts": f"{TODAY}T01:00:00", "text": t} for s, t in (
            ("a", "lesson: applied check: slow browser test"), ("a", "slow browser test again"),
            ("b", "friction: wrong reference path"), ("b", "review: slow browser test"))])
        run = lambda *x: self.run_cli(["candidate", "--cwd", str(self.cwd), *x])[1].splitlines()  # noqa: E731
        ask = lambda scope, match, cost, lines: run("--scope", scope, "--match", match, "--cost", str(cost), "--lines", str(lines))  # noqa: E731
        out = ask("flow", "browser test", 12, 3)  # one session noted it twice, a review note does not count: seen 2
        self.assertEqual(out[0], "candidate: propose (FLOW) · seen in 2 sessions · cost 12 calls · 3 lines")
        self.assertEqual(len(out), 4)
        self.assertIn("propose ·", ask("flow", "browser test", 12, 30)[0])  # large: no mark
        self.assertIn("propose ·", ask("flow", "browser test", 2, 3)[0])  # cheap but repeated: no mark
        self.assertIn("propose ·", ask("flow", "never seen", 10, 3)[0])  # once, but costly
        self.assertIn("drop ·", ask("flow", "never seen", 9, 3)[0])
        self.assertIn("propose ·", ask("repo", "never seen", 3, 3)[0])  # a repo's own fix has a lower bar
        self.assertIn("drop ·", ask("repo", "never seen", 2, 3)[0])
        flow_hook.append(c, [{"type": "note", "session": f"x{i}", "ts": "", "text": "other"} for i in range(8)])
        for bad in (".", "("):  # too broad, not a regex
            with contextlib.redirect_stderr(io.StringIO()):
                rc, _ = self.run_cli(["candidate", "--scope", "flow", "--match", bad, "--cost", "1", "--lines", "1", "--cwd", str(self.cwd)])
            self.assertEqual(rc, 2, bad)

    def notes(self, *items, repo="demo"):
        flow_hook.append(flow_hook.cfg(), [{"type": "note", "session": s, "ts": f"2026-12-{d:02}T01:00:00", "text": t,
                                            "repo": repo} for d, s, t in items])

    def list_notes(self, *a):
        return self.run_cli(["notes", "--cwd", str(self.cwd), *a])[1].splitlines()

    def test_notes_only_this_repo_newest_first(self):
        self.notes((1, "a", "slow browser test"), (3, "b", "wrong reference path"), (4, "b", "review: x"), (5, "b", "prompt: y"))
        self.notes((9, "c", "another project"), repo="other")
        self.assertEqual(self.list_notes(), ["- 2026-12-03 wrong reference path", "- 2026-12-01 slow browser test"])

    def test_notes_none_prints_nothing(self):
        self.notes((9, "c", "another project"), repo="other")
        self.assertEqual(self.run_cli(["notes", "--cwd", str(self.cwd)]), (0, ""))

    def test_notes_capped(self):
        # words with no letters in common, 300+ bytes per note: the size cap bites before --max
        self.notes(*((1 + i % 28, f"s{i}", " ".join(f"{chr(97 + i % 26)}{chr(97 + i // 26)}{chr(97 + j)}→" for j in range(26)) * 3)
                     for i in range(60)))
        out = self.list_notes("--max", "60")
        self.assertLess(len(out), 60)
        self.assertLessEqual(len("\n".join(out).encode()) + 1, 8000)
        self.assertEqual(len(self.list_notes("--max", "2")), 2)

    def test_notes_merge_copies(self):
        self.notes((1, "a", "timing probe showed a long run → optimise first"), (2, "b", "A timing probe showed a long run -> optimise first"),
                   (3, "c", "wrong reference path"))
        self.assertEqual(self.list_notes(), ["- 2026-12-03 wrong reference path",
                                             "- 2026-12-02 (x2) A timing probe showed a long run -> optimise first"])

    # Real pairs from the store, 2026-12: the same problem in other words, and two that only share a topic.
    DISK = ("a disk-wide find timed out (1 call) → search named folders only",
            "a search from the filesystem root ran past the timeout (M) → search only named folders")
    REPLACE = ("a wording change broke tests only where they quoted fragments (2 of 31 files) → search the tests for every "
               "replaced fragment before the full run",
               "a constant of a new test helper hid one of the same name in the program (1 of 31 tests failed) → search the "
               "program for every new global name of a helper before the full run")

    def test_seen_before_true_pair(self):
        self.notes((1, "a", self.DISK[0]))
        note = lambda text: self.run_cli(["note", text, "--cwd", str(self.cwd)])[1]  # noqa: E731
        self.assertEqual(note(self.DISK[1]), f"noted\nseen before: 2026-12-01 {self.DISK[0]}\n")
        _, out = self.run_cli(["verdict", "z", "no", "--note", self.DISK[1], "--cwd", str(self.cwd)])
        self.assertIn("recorded no for z\nseen before: ", out)

    def test_seen_before_false_pair(self):
        self.notes((1, "a", self.REPLACE[0]))
        self.notes((1, "a", self.DISK[0]), repo="other")
        for text in (self.REPLACE[1], self.DISK[1], "review: " + self.REPLACE[0]):  # other problem, other repo, a log line
            self.assertEqual(self.run_cli(["note", text, "--cwd", str(self.cwd)])[1], "noted\n")
        self.notes((2, "z", "slow browser test"))
        _, out = self.run_cli(["verdict", "z", "no", "--note", "slow browser test", "--cwd", str(self.cwd)])
        self.assertNotIn("seen before", out)  # the session's own note is not a repeat

    def test_repeat_metric(self):
        self.notes((1, "a", self.DISK[0]), (2, "b", self.DISK[1]), (3, "c", "wrong reference path"))
        ss = [{"session": x} for x in "abcd"]  # d left no note: unknown, not counted
        notes = flow_hook.load(flow_hook.cfg())[2]
        self.assertEqual(flow_hook.metric_of("repeat", ss, {}, {}, notes), (1 / 3, 3))

    def test_changes_are_assessed(self):
        c, day = flow_hook.cfg(), (date.today() - timedelta(days=2)).isoformat()
        (self.projects / "prompts" / "quick_v1.md").write_text("Quick check: x\n")
        flow_hook.append(c, [{"type": "version", "version": "1.0", "ts": f"{day}T12:00:00Z", "host": flow_hook.HOST}])
        flow_hook.append(c, [{"type": "session", "session": f"{h}{i}", "repo": "demo", "adopted": True, "host": flow_hook.HOST,
                              "start": f"{day}T{h}:{i:02}:00Z", "end": f"{day}T{h}:{i:02}:30Z", "tools": 40 if h == "10" else 20 + i % 2 * 10,
                              "ctx_end": 1000, "start_ref": "" if i % 2 else "quick_v1.md"} for h in ("10", "14") for i in range(15)])
        _, out = self.run_cli(["change", "add", "quick check", "--metric", "tools", "--used-if", "Quick check:", "--version", "1.0"])
        self.assertEqual(out, "recorded C1\n")
        self.run_cli(["change", "add", "other", "--metric", "done", "--version", "1.0"])
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_cli(["change", "add", "z", "--metric", "done", "--version", "8.8"])[0], 2)
            self.assertEqual(self.run_cli(["change", "judge", "C9", "keep", "--why", "x"])[0], 2)
        (self.folder / "prev.jsonl").unlink()
        (self.folder / "cur.jsonl").unlink()
        rep = self.run_cli(["report", "--days", "14"])[1].splitlines()
        i = rep.index("## changes (open 2; judged none; before/after, not a controlled test)")
        self.assertEqual(rep[i + 1], "JUDGE C1 v1.0: quick check\ttools 40 (n 15) → 20 (n 15)\tbetter\twith it 20 (n 8), without 30 (n 7)")
        self.assertEqual(rep[i + 2], "C2 v1.0: other\tdone - (n 0) → - (n 0)\twait: 0/15 sessions")
        self.run_cli(["change", "judge", "C1", "keep", "--why", "fewer calls"])
        self.assertIn("## changes (open 1; judged keep 1;", self.run_cli(["report", "--days", "14"])[1])
        for args, want in ((("done", .5, .7), "better"), (("reworked", .1, .3), "worse"), (("ctx", 100, 95), "same"), (("ctx", 100, 80), "better")):
            self.assertEqual(flow_hook.moved(*args), want)

    def test_plan_cap_counts_the_start(self):
        units = flow_hook.parse_units("S,S,M:sub")
        self.assertEqual(flow_hook.plan_cap(units), flow_hook.CTX_START + 2 * flow_hook.SIZES["S"])
        self.assertEqual(flow_hook.plan_cap(flow_hook.parse_units("M:sub")), flow_hook.CTX_START + flow_hook.SIZES["S"])
        self.assertLess(flow_hook.plan_cap(flow_hook.parse_units("S,S,S")), flow_hook.cfg()["limit"])

    def test_plan_and_subagents(self):
        sub = self.folder / "prev" / "subagents"
        sub.mkdir(parents=True)
        (sub / "agent-x.jsonl").write_text(json.dumps({"type": "assistant", "isSidechain": True, "message": {
            "model": "claude-haiku-5-5", "usage": {"input_tokens": 1000, "output_tokens": 500}}}))
        self.write_progress()
        os.utime(self.folder / "cur.jsonl", (2e9, 2e9))  # newest transcript = latest
        rc, out = self.run_cli(["plan", "latest", "--units", "S,M:sub", "--cwd", str(self.cwd)])
        self.assertEqual(rc, 0, out)
        with contextlib.redirect_stderr(io.StringIO()):
            rc, _ = self.run_cli(["plan", "latest", "--units", "L", "--cwd", str(self.cwd)])
        self.assertEqual(rc, 2)  # L is refused: split it
        self.run_cli(["plan", "latest", "--done", "1", "--cwd", str(self.cwd)])
        _, rep = self.run_cli(["report", "--days", "14"])
        line = next(x for x in rep.splitlines() if x.startswith("planned sessions"))
        self.assertIn("units done 1/2\tdelegated units 1\tctx end within plan 0/1", line)  # 270k > start + S cap
        self.assertIn("subagents 1 in 1 sessions\tsubagent tokens med per session 2k\tmodels haiku-5-5:1", line)
        self.assertIn("\tcommitted with/without subagents 0/0 vs 0/0", line)

    def test_review_ready(self):
        new = {f"s{i}": {"adopted": True, "end": f"{TODAY}T10:00:00Z"} for i in range(15)}
        now = flow_hook.dt.datetime.now()
        old_note = [{"text": "review: x", "ts": (now - timedelta(days=8)).isoformat()}]
        self.assertIn("review ready: 15 new adopted sessions", flow_hook.review_line(new, old_note))
        recent = [{"text": "review: y", "ts": (now - timedelta(days=2)).isoformat()}]
        self.assertEqual(flow_hook.review_line(new, recent), "")  # fewer than 7 days
        self.assertEqual(flow_hook.review_line(dict(list(new.items())[:14]), old_note), "")  # fewer than 15
        flow_hook.FLOW_ROOT, saved = self.cwd, flow_hook.FLOW_ROOT
        try:
            for i in range(15):
                (self.folder / f"n{i}.jsonl").write_text("\n".join(map(json.dumps, rows(TODAY, str(self.cwd), [9000], 1))))
            self.write_progress()
            _, out = self.run_cli(["session-start"], {"session_id": "cur", "cwd": str(self.cwd), "source": "startup"})
            self.assertIn("review ready: 16 new adopted sessions, no review note yet", out)
        finally:
            flow_hook.FLOW_ROOT = saved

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
