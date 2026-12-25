#!/usr/bin/env python3
"""Aggregate Claude Code transcripts into per-repo workflow metrics. Prints numbers only.

Reads ~/.claude/projects/*/*.jsonl (main sessions; subagent files live in subfolders and are skipped).
Never prints message text: only counts, token figures, model ids, slash-command names and repo names.
Write the output to the scratchpad or a gitignored folder: repo names can be private.

  python3 scripts/measure.py                       # last 30 days, per-repo table on stdout
  python3 scripts/measure.py --sessions out.tsv    # also one row per session
  python3 scripts/measure.py --root DIR --now 2026-12-12 --days 30 --window 1000000

Per session: tool calls, user prompts, interrupts, context at the last main-chain reply
(input + cache-creation + cache-read tokens), peak context, auto-compactions, closing slash command,
start type (prompt file from --prompts-dir, other .md file, free text), main model, files edited by
Edit/Write tools, fix_ask (one of the first free-text prompts asks for a correction; None when the first
prompts are only commands or file references: undecidable, never counted as yes), corrections (every free-text
prompt that asks for a correction; it feeds the retro trigger of /end), ref_from (where start_ref comes from:
"typed" by the user, "handoff" = the first prompt file read right after /start, "" = none).
"""

import argparse
import collections
import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

CMD = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")
MD_FILE = re.compile(r"[\w./~-]+\.md\b")
PROMPT_FILE = re.compile(r"[\w./~-]*prompts/[\w.-]+\.md\b")
HANDOFF_CALLS = 12  # after /start, the prompt named by the handoff is read within these tool calls
CLOSE_DEFAULT = r"^/?end$|session-end|post-changes|workflow-retro|handoff|wrap"
INTERRUPT = "[Request interrupted by user"
EDIT_TOOLS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
FIX = re.compile(r"\b(fix|bug|broken|wrong|revert|undo|regression|not working|doesn'?t work|still fails?|"
                 r"correggi|sistema|non funziona|sbagliat\w*|errore|rotto|ripristina|annulla)\b", re.I)
FIX_PROMPTS = 3  # free-text prompts scanned for a correction request
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)  # injected text, not the user's


def ctx_tokens(usage):
    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    return sum(int(usage.get(k) or 0) for k in keys)


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def is_tool_result(content):
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def repo_of(cwd, projects_dir):
    if not cwd:
        return None
    p = Path(cwd)
    try:
        rel = p.relative_to(projects_dir)
        return rel.parts[0] if rel.parts else p.name
    except ValueError:
        return p.name


def parse_session(path, projects_dir, prompt_names=(), close_re=re.compile(CLOSE_DEFAULT)):
    s = {
        "file": path.name, "repo": None, "cwd": None, "start": None, "end": None, "tools": set(), "prompts": 0,
        "interrupts": 0, "ctx_end": 0, "ctx_peak": 0, "compactions": 0, "close": "", "start_type": "", "start_ref": "",
        "models": collections.Counter(), "edited": set(), "fix_ask": None, "_free": 0,
        "corrections": 0, "ref_from": "",
    }
    for line in path.read_text(errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict) or row.get("isSidechain"):
            continue
        kind = str(row.get("type", "")).lower()
        ts = row.get("timestamp")
        if ts:
            s["start"] = s["start"] or ts
            s["end"] = ts
        if s["repo"] is None and row.get("cwd"):
            s["repo"], s["cwd"] = repo_of(row["cwd"], projects_dir), row["cwd"]
        if kind == "system" and row.get("subtype") == "compact_boundary":
            s["compactions"] += 1
        msg = row.get("message") if isinstance(row.get("message"), dict) else {}
        if kind == "assistant":
            usage = msg.get("usage") or {}
            model = msg.get("model") or ""
            if usage and not model.startswith("<"):
                c = ctx_tokens(usage)
                s["ctx_end"], s["ctx_peak"] = c, max(s["ctx_peak"], c)
                s["models"][model] += 1
            for b in msg.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    s["tools"].add(b.get("id") or f"{len(s['tools'])}")
                    key = EDIT_TOOLS.get(b.get("name"))
                    f = (b.get("input") or {}).get(key) if key else None
                    if isinstance(f, str) and f:
                        s["edited"].add(f)
                    if not s["start_ref"] and re.match(r"slash:.*start$", s["start_type"]) and len(s["tools"]) <= HANDOFF_CALLS:
                        i = b.get("input") or {}
                        ref = PROMPT_FILE.search(str({"Read": i.get("file_path"), "Bash": i.get("command")}.get(b.get("name")) or ""))
                        if ref:
                            s["start_ref"], s["ref_from"] = ref.group(0), "handoff"
        elif kind == "user" and not row.get("isMeta") and not row.get("isCompactSummary"):
            content = msg.get("content")
            if is_tool_result(content):
                continue
            text = text_of(content)
            if INTERRUPT in text:
                s["interrupts"] += 1
                continue
            cmds = CMD.findall(text)
            for c in cmds:
                if close_re.search(c):
                    s["close"] = c
            s["prompts"] += 1
            if not cmds and FIX.search(REMINDER.sub("", text)):
                s["corrections"] += 1
            if not cmds and s["_free"] < FIX_PROMPTS and s["fix_ask"] is not True:
                s["_free"] += 1
                if FIX.search(text):
                    s["fix_ask"] = True
                elif not MD_FILE.search(text):
                    s["fix_ask"] = False  # free text without a correction request
            if not s["start_type"]:
                ref = MD_FILE.search(text)
                s["start_ref"], s["ref_from"] = (ref.group(0), "typed") if ref else ("", "")
                if any(n in text for n in prompt_names) or "prompts/" in text:
                    s["start_type"] = "prompt_file"
                elif cmds:
                    s["start_type"] = "slash:" + cmds[0]
                elif MD_FILE.search(text):
                    s["start_type"] = "md_file"
                else:
                    s["start_type"] = "free"
    s["tools"] = len(s["tools"])
    s["edited"] = sorted(s["edited"])
    s.pop("_free")
    s["model"] = s["models"].most_common(1)[0][0] if s["models"] else ""
    return s


def lessons_counts(paths):
    """{notebook: Counter(status)} for lesson lines (`- YYYY-MM-DD · ...`)."""
    out = {}
    for p in paths:
        c = collections.Counter()
        for line in Path(p).read_text(errors="replace").splitlines():
            if re.match(r"- \d{4}-\d{2}-\d{2} · ", line):
                m = re.search(r"status:\s*([\w-]+)", line)
                c[m.group(1) if m else "none"] += 1
        out[Path(p).parent.name] = c
    return out


def pct(n, d):
    return f"{100 * n / d:.0f}%" if d else "-"


def med(xs):
    return int(statistics.median(xs)) if xs else 0


def table(sessions, window, limit_share):
    by = collections.defaultdict(list)
    for s in sessions:
        by[s["repo"] or "?"].append(s)
    limit = window * limit_share
    head = ("repo", "sess", "tools_med", "tools_max", "ctx_end_med_k", "ctx_end_max_k", "end>limit",
            "compacted", "closed", "from_prompt", "interrupts", "models")
    rows = ["\t".join(head)]
    for repo, ss in sorted(by.items(), key=lambda kv: -len(kv[1])):
        models = collections.Counter(s["model"] for s in ss if s["model"])
        rows.append("\t".join(map(str, (
            repo, len(ss), med([s["tools"] for s in ss]), max(s["tools"] for s in ss),
            med([s["ctx_end"] for s in ss]) // 1000, max(s["ctx_end"] for s in ss) // 1000,
            sum(s["ctx_end"] > limit for s in ss), sum(s["compactions"] > 0 for s in ss),
            sum(bool(s["close"]) for s in ss), sum(s["start_type"] == "prompt_file" for s in ss),
            sum(s["interrupts"] for s in ss),
            ",".join(f"{m.replace('claude-', '')}:{n}" for m, n in models.most_common(3)),
        ))))
    n = len(sessions)
    rows.append(
        f"TOTAL\t{n} sessions; tools/session median {med([s['tools'] for s in sessions])}; "
        f"end ctx median {med([s['ctx_end'] for s in sessions]) // 1000}k of {window // 1000}k; "
        f"end > {limit_share:.0%} window {pct(sum(s['ctx_end'] > limit for s in sessions), n)}; "
        f"compacted {pct(sum(s['compactions'] > 0 for s in sessions), n)}; "
        f"closed with skill {pct(sum(bool(s['close']) for s in sessions), n)}; "
        f"from prompt file {pct(sum(s['start_type'] == 'prompt_file' for s in sessions), n)}"
    )
    return "\n".join(rows)


def main(argv=None):
    home = Path.home()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=home / ".claude" / "projects")
    ap.add_argument("--projects-dir", type=Path, default=home / "projects")
    ap.add_argument("--prompts-dir", type=Path, default=home / "projects" / "prompts")
    ap.add_argument("--lessons", nargs="*", default=None, help="LESSONS.md files (default ~/projects/*/LESSONS.md)")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--now", help="YYYY-MM-DD (default today)")
    ap.add_argument("--window", type=int, default=1_000_000, help="context window in tokens")
    ap.add_argument("--limit-share", type=float, default=0.30, help="share of window counted as saturated")
    ap.add_argument("--close", default=CLOSE_DEFAULT, help="regex of closing slash commands")
    ap.add_argument("--sessions", type=Path, help="write one TSV row per session here")
    a = ap.parse_args(argv)

    now = dt.date.fromisoformat(a.now) if a.now else dt.date.today()
    since = (now - dt.timedelta(days=a.days)).isoformat()
    names = [p.name for p in a.prompts_dir.glob("*.md")] if a.prompts_dir.is_dir() else []
    close_re = re.compile(a.close)
    sessions = []
    for f in sorted(a.root.glob("*/*.jsonl")):
        s = parse_session(f, a.projects_dir, names, close_re)
        if s["end"] and s["end"][:10] >= since and s["end"][:10] <= now.isoformat() and s["ctx_end"]:
            sessions.append(s)
    if not sessions:
        print("no sessions in range", file=sys.stderr)
        return 1
    print(table(sessions, a.window, a.limit_share))

    lessons = a.lessons if a.lessons is not None else sorted(map(str, a.projects_dir.glob("*/LESSONS.md")))
    for repo, c in lessons_counts(lessons).items():
        new = c.get("new", 0)
        print(f"LESSONS\t{repo}\ttotal {sum(c.values())}\tnew {new}\tconsolidated {sum(c.values()) - new}")

    if a.sessions:
        cols = ("repo", "file", "start", "end", "tools", "prompts", "interrupts", "ctx_end", "ctx_peak",
                "compactions", "close", "start_type", "start_ref", "model")
        with a.sessions.open("w") as fh:
            fh.write("\t".join(cols) + "\n")
            for s in sessions:
                fh.write("\t".join(str(s[c]) for c in cols) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
