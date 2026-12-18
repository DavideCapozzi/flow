#!/usr/bin/env python3
"""flow loop: measure every Claude Code session, ask for the done-when verdict, report per prompt and repo.

Hooks (installed globally by scripts/install.sh; stdin = hook payload, stdout goes into Claude's context):
  flow_hook.py session-start     ingest unmeasured transcripts; one-line summary of the last session here
                                 and of progress.json (no verdict question: /end judges the done-when)
  flow_hook.py prompt            silent below FLOW_CTX_LIMIT; above it, one line: finish the step, then /end
CLI:
  flow_hook.py ingest [--days 60]          measure transcripts not yet in the store
  flow_hook.py now [--cwd DIR]             metrics of the newest session of DIR (used by /end)
  flow_hook.py verdict SID|latest yes|partial|no [--by check|user] [--note TEXT] [--cwd DIR]
  flow_hook.py budget [--cwd DIR]          call budget for the next handoff, from this repo's measured sessions
  flow_hook.py note TEXT                   a workflow note or an applied review change
  flow_hook.py report [--days 14]          per repo and per prompt, with REVIEW flags (used by /flow-review)

Store: $FLOW_DATA/records-<host>.jsonl, one file per machine (default ~/.local/share/flow, outside every
repo; point FLOW_DATA at a clone of the private flow-data repo to merge machines). Never in a public repo.
A repo is identified by its git remote (owner/name), so laptop and workstation sessions merge.
In a repo with progress.json the start hook also runs `git fetch` and lists open `decision` issues, in
parallel and killed at FLOW_NET_TIMEOUT seconds (default 2), so the hook stays under 3 s (FLOW_OFFLINE=1 skips both).
Env: FLOW_CTX_LIMIT (tokens, default 250000), FLOW_DATA, CLAUDE_PROJECTS (~/.claude/projects),
FLOW_PROJECTS_DIR (~/projects), FLOW_PROMPTS_DIR (~/projects/prompts). Hooks never fail: errors exit 0.
"""

import argparse
import collections
import contextlib
import datetime as dt
import json
import math
import os
import re
import signal
import socket
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure  # noqa: E402
import progress  # noqa: E402

HOME = Path.home()
SELF = Path(__file__).resolve()
VERDICTS = ("yes", "partial", "no")
BUDGET = re.compile(r"(?:budget|≤|<=)\D{0,12}?(\d+)\s*(?:tool\s*)?call", re.I)
NEXT_PROMPT = Path("_agent") / "NEXT_SESSION.md"  # legacy handoff, read only when progress.json is missing
HOST = re.sub(r"[^\w.-]", "-", socket.gethostname()) or "host"
_REPO_IDS = {}
NET_TIMEOUT = 2.0  # seconds for fetch + gh together; the whole start hook must stay under 3 s
YES_MIN = 0.70  # a prompt or repo below this done rate (>= 2 verdicts) is flagged for review


def env_path(name, default):
    return Path(os.environ.get(name) or default).expanduser()


def cfg():
    return {
        "data": env_path("FLOW_DATA", HOME / ".local/share/flow"),
        "root": env_path("CLAUDE_PROJECTS", HOME / ".claude/projects"),
        "projects": env_path("FLOW_PROJECTS_DIR", HOME / "projects"),
        "prompts": env_path("FLOW_PROMPTS_DIR", HOME / "projects/prompts"),
        "limit": int(os.environ.get("FLOW_CTX_LIMIT") or 250_000),
    }


def k(n):
    return f"{round(n / 1000)}k"


# ---------- store ----------
def store_file(c):
    own, legacy = c["data"] / f"records-{HOST}.jsonl", c["data"] / "records.jsonl"
    if legacy.is_file() and not own.exists():
        legacy.rename(own)
    return own


def load(c):
    sessions, verdicts, notes = {}, {}, []
    store_file(c)
    for f in sorted(c["data"].glob("records*.jsonl")):
        for line in f.read_text(errors="replace").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = r.get("type")
            if t == "session":
                sessions[r["session"]] = r
            elif t == "verdict":
                verdicts[r["session"]] = r
            elif t == "note":
                notes.append(r)
    return sessions, verdicts, notes


def append(c, records):
    if not records:
        return
    c["data"].mkdir(parents=True, exist_ok=True)
    with store_file(c).open("a") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def budget_of(ref, cwd, prompts):
    if not ref:
        return None
    p = Path(ref).expanduser()
    for cand in (p, Path(cwd or ".") / p, prompts / p.name):
        try:
            if cand.is_file():
                m = BUDGET.search(cand.read_text(errors="replace")[:20_000])
                return int(m.group(1)) if m else None
        except OSError:
            continue
    return None


def repo_id(cwd):
    """owner/name from the git remote of cwd, or None (no repo, no remote, folder gone)."""
    if not cwd:
        return None
    cwd = str(cwd)
    if cwd not in _REPO_IDS:
        url = ""
        if Path(cwd).is_dir():
            try:
                url = subprocess.run(["git", "-C", cwd, "remote", "get-url", "origin"], capture_output=True,
                                     text=True, timeout=3).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass
        m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
        _REPO_IDS[cwd] = m.group(1) if m else None
    return _REPO_IDS[cwd]


def key_of(s):
    return s.get("repo_id") or s.get("repo") or "?"


def record_of(path, c, cwd=None):
    s = measure.parse_session(path, c["projects"])
    s.pop("models", None)
    s.update(type="session", session=path.stem, size=path.stat().st_size, host=HOST, repo_id=repo_id(s.pop("cwd")),
             budget=budget_of(s["start_ref"], cwd or (c["projects"] / (s["repo"] or "")), c["prompts"]))
    return s


def ingest(c, days=60, skip=None):
    sessions, _, _ = load(c)
    cutoff = time.time() - days * 86400
    new = []
    for f in sorted(c["root"].glob("*/*.jsonl")):
        st = f.stat()
        old = sessions.get(f.stem, {})
        if f.stem == skip or st.st_mtime < cutoff or (old.get("size") == st.st_size and "host" in old):
            continue  # records written before hosts/repo ids existed lack "host": measured again once
        new.append(record_of(f, c))
    append(c, new)
    return len(new)


# ---------- context ----------
def tail_ctx(path, tail=4_000_000):
    """Context tokens of the last main-chain reply, reading only the end of the transcript."""
    with open(path, "rb") as fh:
        size = fh.seek(0, 2)
        fh.seek(max(0, size - tail))
        lines = fh.read().decode(errors="replace").splitlines()
    for line in reversed(lines[1:] if size > tail else lines):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("type") == "assistant" and not r.get("isSidechain"):
            u = (r.get("message") or {}).get("usage")
            if u:
                return measure.ctx_tokens(u)
    return 0


def project_folder(c, cwd):
    return c["root"] / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def latest_transcript(c, cwd):
    files = sorted(project_folder(c, cwd).glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


# ---------- hooks ----------
def hook_session_start(c, payload):
    if payload.get("source") == "compact":
        return ""
    sid, cwd = payload.get("session_id"), payload.get("cwd") or os.getcwd()
    ingest(c, skip=sid)
    sessions, verdicts, _ = load(c)
    rid = repo_id(cwd)
    repo = rid or measure.repo_of(cwd, c["projects"])
    mine = [s for s in sessions.values() if key_of(s) == repo and s["session"] != sid and s.get("ctx_end")]
    out = []
    if mine:
        last = max(mine, key=lambda s: s.get("end") or "")
        v = verdicts.get(last["session"], {}).get("verdict")
        out.append(f"[flow] last session in {repo} ({(last.get('end') or '')[:10]}, {last.get('host') or HOST}): "
                   f"{last['tools']} tool calls, "
                   f"context at end {k(last['ctx_end'])}, closed: {last.get('close') or 'no'}, "
                   f"done-when: {v or 'not recorded'}.")
    prog, nxt = Path(cwd) / "progress.json", Path(cwd) / NEXT_PROMPT
    if prog.is_file():
        try:
            out.append("[flow] " + progress.summary(progress.load(prog)) + ". Handoff in progress.json: /start.")
        except (OSError, ValueError, AttributeError, TypeError):
            out.append(f"[flow] progress.json is unreadable: python3 {SELF.parent / 'progress.py'} check")
        if not os.environ.get("FLOW_OFFLINE"):
            out += remote_lines(cwd)
    elif nxt.is_file():
        day = dt.date.fromtimestamp(nxt.stat().st_mtime).isoformat()
        out.append(f"[flow] next-session prompt: {NEXT_PROMPT} ({day}); offer to run it (/start).")
    return "\n".join(out)


def run_parallel(cmds, cwd, deadline):
    """Start every command at once; kill the process group of any still running at the deadline.
    Returns (returncode, stdout) per command, or None when it failed to start or was killed."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1")
    procs = []
    for cmd in cmds:
        try:
            procs.append(subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, text=True, env=env, start_new_session=True))
        except OSError:
            procs.append(None)
    end, out = time.monotonic() + deadline, []
    for p in procs:
        if p is None:
            out.append(None)
            continue
        try:
            so, _ = p.communicate(timeout=max(0.0, end - time.monotonic()))
            out.append((p.returncode, so))
        except subprocess.TimeoutExpired:
            if p.poll() is not None:  # finished in time while an earlier command used up the deadline
                out.append((p.returncode, p.communicate()[0]))
                continue
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)  # the group: also the ssh child of git fetch
            p.wait()
            p.stdout.close()
            out.append(None)
    return out


def remote_lines(cwd, deadline=None):
    """Other machine or dashboard changed something: commits to pull, decisions answered as issues."""
    if deadline is None:
        try:
            deadline = float(os.environ.get("FLOW_NET_TIMEOUT") or NET_TIMEOUT)
        except ValueError:
            deadline = NET_TIMEOUT
    _, issues = run_parallel([["git", "-C", cwd, "fetch", "--quiet"],
                              ["gh", "issue", "list", "--label", "decision", "--state", "open", "--json",
                               "number,title", "--limit", "20"]], cwd, deadline)
    out = []
    try:  # local: after a killed fetch the counts are those of the last fetch
        r = subprocess.run(["git", "-C", cwd, "rev-list", "--count", "--left-right", "HEAD...@{u}"],
                           capture_output=True, text=True, timeout=1)
        ahead, behind = map(int, r.stdout.split()) if r.returncode == 0 else (0, 0)
        if behind:
            out.append(f"[flow] remote is {behind} commit(s) ahead (other machine or dashboard): propose "
                       "`git pull` to the user before editing anything.")
        if ahead:
            out.append(f"[flow] {ahead} local commit(s) not pushed: remind the user to push before switching machine.")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        listed = json.loads(issues[1]) if issues and issues[0] == 0 and issues[1].strip() else []
        if listed:
            text = "; ".join(f"#{i['number']} {i['title'][:80]}" for i in listed)
            out.append(f"[flow] decisions taken in the dashboard: {text}. Apply each to progress.json and the "
                       "repo files, then propose closing the issue (gh issue close N).")
    except (ValueError, TypeError, KeyError):
        pass
    return out


def hook_prompt(c, payload):
    path = payload.get("transcript_path")
    if not path or not Path(path).is_file():
        return ""
    ctx = tail_ctx(path)
    if ctx < c["limit"]:
        return ""
    return (f"[flow] context {k(ctx)} >= {k(c['limit'])}: finish the current step only, then tell the user "
            "to run /end (or this repo's end skill) and continue in a new session.")


# ---------- report ----------
def med(xs):
    return int(statistics.median(xs)) if xs else 0


def group_line(name, ss, verdicts, limit):
    vs = [verdicts[s["session"]]["verdict"] for s in ss if s["session"] in verdicts]
    yes = vs.count("yes") / len(vs) if vs else None
    budgeted = [s for s in ss if s.get("budget")]
    over = sum(s["tools"] > s["budget"] for s in budgeted)
    closed = sum(bool(s.get("close")) or s["session"] in verdicts for s in ss) / len(ss)
    flags = []
    if yes is not None and len(vs) >= 2 and yes < YES_MIN:
        flags.append(f"done {yes:.0%} < {YES_MIN:.0%}")
    if med([s["ctx_end"] for s in ss]) >= limit:
        flags.append("median context over limit")
    if budgeted and over / len(budgeted) >= 0.5:
        flags.append("over budget in >= half the sessions")
    line = (f"{name}\tn {len(ss)}\tverdicts {len(vs)} (yes {vs.count('yes')}, partial {vs.count('partial')}, "
            f"no {vs.count('no')})\ttools med {med([s['tools'] for s in ss])}\tover budget {over}/{len(budgeted)}"
            f"\tctx end med {k(med([s['ctx_end'] for s in ss]))}\tclosed or judged {closed:.0%}"
            f"\tinterrupts {sum(s.get('interrupts', 0) for s in ss)}"
            f"\tby check {sum(verdicts[s['session']].get('by') == 'check' for s in ss if s['session'] in verdicts)}"
            f"\tctx end > limit {sum(s['ctx_end'] >= limit for s in ss) / len(ss):.0%}")
    return ("REVIEW " if flags else "") + line + (f"\t[{'; '.join(flags)}]" if flags else "")


def report(c, days):
    ingest(c)
    sessions, verdicts, notes = load(c)
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    ss = [s for s in sessions.values() if s.get("ctx_end") and (s.get("end") or "")[:10] >= since]
    if not ss:
        return f"no sessions in the last {days} days"
    hosts = collections.Counter(s.get("host") or "?" for s in ss)
    out = [f"# flow report, last {days} days, {len(ss)} sessions "
           f"({', '.join(f'{h} {n}' for h, n in hosts.most_common())}), context limit {k(c['limit'])}, "
           f"from _agent/prompts {sum('_agent/prompts/' in (s.get('start_ref') or '') for s in ss)}", "## by repo"]
    by_repo, by_prompt = collections.defaultdict(list), collections.defaultdict(list)
    for s in ss:
        by_repo[key_of(s)].append(s)
        if s.get("start_ref"):
            by_prompt[re.sub(r"_v[\d.]+\.md$|\.md$", "", Path(s["start_ref"]).name)].append(s)
    out += [group_line(r, v, verdicts, c["limit"]) for r, v in sorted(by_repo.items(), key=lambda kv: -len(kv[1]))]
    out.append("## by start prompt (version suffix dropped)")
    out += [group_line(p, v, verdicts, c["limit"]) for p, v in sorted(by_prompt.items(), key=lambda kv: -len(kv[1]))]
    out.append("## all")
    out.append(group_line("ALL", ss, verdicts, c["limit"]))
    recent = [n for n in notes if (n.get("ts") or "")[:10] >= since]
    out.append(f"## notes ({len(recent)})")
    out += [f"- {n['ts'][:10]} {n.get('repo') or ''}: {n['text']}" for n in recent[-20:]]
    return "\n".join(out)


def budget_line(c, cwd, days=14):
    """Budget for the next session = median tool calls of recent working sessions (>= 10 calls) in
    this repo, or in all repos with fewer than 3; plus how far budgeted sessions overran (notes: budgets
    estimated by hand ran 1.4-3x over)."""
    ingest(c)
    sessions, _, _ = load(c)
    cur = latest_transcript(c, cwd)
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    pool = [s for s in sessions.values() if s.get("ctx_end") and s["tools"] >= 10
            and s["session"] != (cur.stem if cur else None) and (s.get("end") or "")[:10] >= since]
    repo = repo_id(cwd) or measure.repo_of(cwd, c["projects"])
    mine = [s for s in pool if key_of(s) == repo]
    src, ss = (repo, mine) if len(mine) >= 3 else ("all repos", pool)
    if not ss:
        return "budget: no measured sessions yet; estimate it and say it is an estimate"
    tools = sorted(s["tools"] for s in ss)
    sug = math.ceil(statistics.median(tools) / 5) * 5
    line = (f"budget suggestion: {sug} tool calls (median of {len(ss)} sessions in {src}, last {days} days, "
            f"range {tools[0]}-{tools[-1]})")
    budgeted = [s for s in ss if s.get("budget")]
    if budgeted:
        ratio = statistics.median(s["tools"] / s["budget"] for s in budgeted)
        line += (f"; budgeted sessions used {ratio:.1f}x their budget "
                 f"({sum(s['tools'] > s['budget'] for s in budgeted)}/{len(budgeted)} over)")
    return line + ". Use it unless the next goal is clearly smaller (say why)."


def now_line(c, cwd):
    f = latest_transcript(c, cwd)
    if not f:
        return "no transcript for this folder"
    s = record_of(f, c, cwd)
    return (f"session {s['session']}: {s['tools']} tool calls (budget {s['budget'] or 'none'}), "
            f"{s['prompts']} prompts, {s['interrupts']} interrupts, context {k(s['ctx_end'])} "
            f"(peak {k(s['ctx_peak'])}), {s['compactions']} compactions, start: {s['start_ref'] or s['start_type']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("session-start")
    sub.add_parser("prompt")
    p = sub.add_parser("ingest")
    p.add_argument("--days", type=int, default=60)
    p = sub.add_parser("now")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("verdict")
    p.add_argument("session")
    p.add_argument("verdict", choices=VERDICTS)
    p.add_argument("--by", choices=("check", "user"), default="user", help="who judged: the done-when check or the user")
    p.add_argument("--note", default="")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("note")
    p.add_argument("text")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("budget")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("report")
    p.add_argument("--days", type=int, default=14)
    a = ap.parse_args(argv)
    c = cfg()

    if a.cmd in ("session-start", "prompt"):
        try:
            payload = json.load(sys.stdin)
            out = (hook_session_start if a.cmd == "session-start" else hook_prompt)(c, payload)
        except Exception as e:  # a hook must never block a session
            out = f"[flow] hook error ({type(e).__name__}); run: python3 {SELF} ingest" if a.cmd == "session-start" else ""
        if out:
            print(out)
        return 0
    ts = dt.datetime.now().isoformat(timespec="seconds")
    if a.cmd == "ingest":
        print(f"ingested {ingest(c, a.days)} transcripts into {store_file(c)}")
    elif a.cmd == "now":
        print(now_line(c, a.cwd))
    elif a.cmd == "verdict":
        sid = a.session
        if sid == "latest":
            f = latest_transcript(c, a.cwd)
            if not f:
                print("no transcript for this folder", file=sys.stderr)
                return 1
            sid = f.stem
        repo = repo_id(a.cwd) or measure.repo_of(a.cwd, c["projects"])
        append(c, [{"type": "verdict", "session": sid, "verdict": a.verdict, "by": a.by, "ts": ts, "repo": repo,
                       "host": HOST}])
        if a.note:
            append(c, [{"type": "note", "session": sid, "text": a.note, "ts": ts, "repo": repo}])
        print(f"recorded {a.verdict} for {sid}")
    elif a.cmd == "note":
        append(c, [{"type": "note", "text": a.text, "ts": ts, "host": HOST,
                    "repo": repo_id(a.cwd) or measure.repo_of(a.cwd, c["projects"])}])
        print("noted")
    elif a.cmd == "budget":
        print(budget_line(c, a.cwd))
    elif a.cmd == "report":
        print(report(c, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
