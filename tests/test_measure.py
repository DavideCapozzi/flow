#!/usr/bin/env python3
"""Fixture test for scripts/measure.py: python3 tests/test_measure.py"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import measure  # noqa: E402

P = "/x/projects"


def asst(ts, ctx, tools=(), model="claude-opus-5-5", side=False):
    content = [{"type": "tool_use", "id": t, "name": "Bash"} for t in tools]
    return {"type": "assistant", "timestamp": ts, "cwd": f"{P}/demo/sub", "isSidechain": side,
            "message": {"model": model, "content": content,
                        "usage": {"input_tokens": 1, "cache_read_input_tokens": ctx - 1}}}


def user(ts, text):
    return {"type": "user", "timestamp": ts, "cwd": f"{P}/demo", "message": {"content": text}}


S1 = [  # prompt-file start, 3 tool calls, a compaction, closed with /session-end, an interrupt
    user("2026-12-01T10:00:00Z", "esegui ~/projects/prompts/demo_v1.md"),
    asst("2026-12-01T10:00:05Z", 20_000, ["a", "b"]),
    {"type": "user", "timestamp": "2026-12-01T10:00:06Z",
     "message": {"content": [{"type": "tool_result", "tool_use_id": "a"}]}},
    asst("2026-12-01T10:01:00Z", 400_000, ["c"]),
    asst("2026-12-01T10:01:01Z", 999_000, ["z"], side=True),  # subagent chain: ignored
    {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-12-01T10:02:00Z"},
    user("2026-12-01T10:03:00Z", [{"type": "text", "text": "[Request interrupted by user]"}]),
    user("2026-12-01T10:04:00Z", "<command-name>/session-end</command-name>"),
    asst("2026-12-01T10:05:00Z", 350_000),
]
S2 = [  # free start, no tools, small context, no close
    user("2026-12-02T09:00:00Z", "fix the plot"),
    asst("2026-12-02T09:00:10Z", 30_000, model="claude-sonnet-5-5"),
]
S_OLD = [user("2026-10-01T09:00:00Z", "old"), asst("2026-10-01T09:00:10Z", 10_000)]


class MeasureTest(unittest.TestCase):
    def test_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "transcripts" / "-x-projects-demo"
            root.mkdir(parents=True)
            for name, rows in (("s1.jsonl", S1), ("s2.jsonl", S2), ("old.jsonl", S_OLD)):
                (root / name).write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")
            les = Path(tmp) / "demo" / "LESSONS.md"
            les.parent.mkdir()
            les.write_text("# L\n- 2026-12-01 · demo · s1 · class: cost · status: new\n"
                           "- 2026-12-01 · demo · s1 · class: git · status: flow.md §4\n")
            out_tsv = Path(tmp) / "sessions.tsv"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = measure.main(["--root", str(root.parent), "--projects-dir", P, "--prompts-dir", tmp,
                                   "--lessons", str(les), "--now", "2026-12-12", "--sessions", str(out_tsv)])
            self.assertEqual(rc, 0)
            lines = buf.getvalue().splitlines()
            self.assertEqual(lines[1].split("\t"),
                             ["demo", "2", "1", "3", "190", "350", "1", "1", "1", "1", "1",
                              "opus-5-5:1,sonnet-5-5:1"])
            self.assertIn("end > 30% window 50%", lines[2])
            self.assertEqual(lines[3], "LESSONS\tdemo\ttotal 2\tnew 1\tconsolidated 1")
            rows = [r.split("\t") for r in out_tsv.read_text().splitlines()]
            s1 = dict(zip(rows[0], next(r for r in rows[1:] if r[1] == "s1.jsonl")))
            self.assertEqual((s1["ctx_peak"], s1["prompts"], s1["start_type"], s1["close"]),
                             ("400000", "2", "prompt_file", "session-end"))


if __name__ == "__main__":
    unittest.main()
