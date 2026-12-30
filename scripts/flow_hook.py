#!/usr/bin/env python3
"""flow loop: measure every Claude Code session, derive its outcome from git, report per prompt and repo.

Hooks (installed globally by scripts/install.sh; stdin = hook payload, stdout goes into Claude's context):
  flow_hook.py session-start     ingest unmeasured transcripts; settle the outcome (committed, reworked) of
                                 this repo's earlier sessions; one-line summary of the last session here and
                                 of progress.json; in the flow repo, "review ready" when the data suffice
  flow_hook.py prompt            silent below FLOW_CTX_SOFT; above it: close the step and prepare /end;
                                 above FLOW_CTX_LIMIT: finish the step, then /end; above SUB_MAX subagents: no more
CLI:
  flow_hook.py ingest [--days 60]          measure transcripts not yet in the store
  flow_hook.py now [--cwd DIR]             metrics of the newest session of DIR, whether its retro and the verifier are due (/end)
  flow_hook.py verdict SID|latest yes|no [--note TEXT] [--cwd DIR]   done-when judged by its check
  flow_hook.py plan SID|latest --units S,M:sub,...|--done N [--cwd DIR]  units planned by /start, done at /end
  flow_hook.py verified SID|latest --found N --kept N [--cwd DIR]   a verifier run: findings reported, confirmed by a rerun
  flow_hook.py budget [--cwd DIR]          call estimate for the next handoff (an estimate, never a threshold)
  flow_hook.py note TEXT                   a workflow note, a retro lesson ("lesson: applied|skipped <dest>: ...")
                                           or an applied review change ("review: ...")
                                           prints "seen before" when an earlier session of the repo noted it already
  flow_hook.py notes [--cwd DIR] [--max 40]   the repo's notes, newest first, duplicates merged (/start; nothing if none)
  flow_hook.py candidate --scope flow|repo --match REGEX --cost CALLS --lines N   retro filter: propose, "propose (FLOW)"
                                           or drop, from the earlier sessions whose notes match (ADR 0006)
  flow_hook.py change add TEXT --metric M [--used-if REGEX] [--version V]   a change to flow, with the number it should move
  flow_hook.py change judge ID keep|revert|merge --why TEXT                 its verdict at /flow-review
  flow_hook.py report [--days 14]          adopted repos (with REVIEW flags) and other repos (used by /flow-review)

Outcome, without asking anyone. Files of a session = those its edit tools wrote plus those of the commits in its
own window (its start to the next session's start, at most COMMIT_WINDOW_H after its end), because most sessions
write through Bash. committed = a commit in its own window, or one within COMMIT_WINDOW_H that touches a file it
edited; reworked = the next session in the repo changes one of its files (progress.json apart) and one of its first
free-text prompts asks for a correction. Undecidable (no file known, first prompts only commands or file
references) = null, never yes. A session is adopted when its repo had progress.json at ingest.

Store: $FLOW_DATA/records-<host>.jsonl, one file per machine (default ~/.local/share/flow, outside every
repo; point FLOW_DATA at a clone of the private flow-data repo to merge machines). Never in a public repo.
A repo is identified by its git remote (owner/name), so laptop and workstation sessions merge.
In a repo with progress.json the start hook also runs `git fetch` and lists open `decision` issues, in
parallel and killed at FLOW_NET_TIMEOUT seconds (default 2), so the hook stays under 3 s (FLOW_OFFLINE=1 skips both).
Env: FLOW_CTX_LIMIT (tokens, default 250000), FLOW_CTX_SOFT (default 150000), FLOW_DATA, CLAUDE_PROJECTS (~/.claude/projects),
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
import verifier  # noqa: E402

HOME = Path.home()
SELF = Path(__file__).resolve()
VERDICTS = ("yes", "no")  # by the done-when check; older records may hold "partial"
BUDGET = re.compile(r"(?:budget|≤|<=)\D{0,12}?(\d+)\s*(?:tool\s*)?call", re.I)
NEXT_PROMPT = Path("_agent") / "NEXT_SESSION.md"  # legacy handoff, read only when progress.json is missing
HOST = re.sub(r"[^\w.-]", "-", socket.gethostname()) or "host"
_REPO_IDS = {}
NET_TIMEOUT = 2.0  # seconds for fetch + gh together; the whole start hook must stay under 3 s
YES_MIN = 0.70  # a prompt or repo below this done rate (>= 2 verdicts) is flagged for review
# Fixed values, tuned only by /flow-review (ADR 0004), never by the agent in a session.
COMMIT_WINDOW_H = 48  # a commit this long after the session's end still counts as its outcome
LIVE_H = 1  # a next session with activity this recent may still be running: its first prompts are not final
OUTCOME_RULE = 2  # outcomes settled by an older rule are settled again (rule 1: edit tools only, 2: files from git too)
STATE_FILES = {"progress.json"}  # changes at every session: sharing it is not rework
SUB_MAX = 3  # subagents per session (flow.md §3); above it hook_prompt warns
COMMITTED_MIN = 0.50  # adopted repo or prompt flagged below this commit rate ...
REWORKED_MAX = 0.25  # ... or above this rework rate,
OUTCOME_MIN_N = 4  # with at least this many sessions where the value is known
SIZES = {"S": 60_000, "M": 120_000}  # unit context caps; L (more than M) is split before the session starts
CTX_START = 45_000  # context already used when the first unit starts (system prompt, skills, /start reads)
REVIEW_DAYS, REVIEW_SESSIONS = 7, 15  # "review ready": days since the last review note, new adopted sessions
LESSON_ACCEPT_MIN = 0.30  # retro candidates applied below this share (>= OUTCOME_MIN_N candidates): flagged (ADR 0005)
VERSION = re.compile(r"\(v(\d+(?:\.\d+)+)")  # first line of flow.md
# Retro filter and assessment of changes (ADR 0006), tuned only by /flow-review.
SEEN_MIN = 2  # sessions with the same problem, this one included
COST_MIN = {"flow": 10, "repo": 3}  # tool calls lost in this session that justify a change seen only once
MARK_LINES = 5  # "(FLOW)": seen often, costly and at most this many lines to write
BROAD, BROAD_MIN_N = 1 / 3, 10  # a pattern matching more than this share of the notes finds nothing in particular
SAME = 0.10  # a metric moved by less than this (points for a share, relative for a median) has not moved
METRICS = {"done": 1, "committed": 1, "within": 1,  # 1: higher is better
           "reworked": -1, "rules": -1, "ctx": -1, "tools": -1, "repeat": -1}
# Notes that return in later sessions (ADR 0007), tuned only by /flow-review.
SEEN_SIM, DUP_SIM = 0.21, 0.5  # word overlap (Jaccard) of two notes on the same problem; of two copies of one note
NOTES_BYTES, NOTE_CHARS = 7_500, 300  # `notes` prints at most ~2k tokens, each note cut here
NOTE_TAG = re.compile(r"^(?:lesson: \w+ \w+:|friction:)\s*")
COMMON = set("""the and for with from are was were been its this that not only one two before after when than then into each
every all same more less over under again without instead which had has have did does per unit rule check pointer note lesson
applied skipped friction session""".split())
LESSON = re.compile(r"^lesson: (applied|skipped) (\w+): ")
FLOW_ROOT = SELF.parent.parent


def env_path(name, default):
    return Path(os.environ.get(name) or default).expanduser()


def cfg():
    return {
        "data": env_path("FLOW_DATA", HOME / ".local/share/flow"),
        "root": env_path("CLAUDE_PROJECTS", HOME / ".claude/projects"),
        "projects": env_path("FLOW_PROJECTS_DIR", HOME / "projects"),
        "prompts": env_path("FLOW_PROMPTS_DIR", HOME / "projects/prompts"),
        "limit": int(os.environ.get("FLOW_CTX_LIMIT") or 250_000),
        "soft": int(os.environ.get("FLOW_CTX_SOFT") or 150_000),
    }


def k(n):
    return f"{round(n / 1000)}k"


# ---------- store ----------
def store_file(c):
    own, legacy = c["data"] / f"records-{HOST}.jsonl", c["data"] / "records.jsonl"
    if legacy.is_file() and not own.exists():
        legacy.rename(own)
    return own


def load(c, extra=None):
    """sessions, verdicts, notes; with a dict `extra`, also extra["outcome"] and extra["plan"] per session
    (later records update earlier ones field by field)."""
    sessions, verdicts, notes = {}, {}, []
    if extra is not None:
        extra.setdefault("outcome", {})
        extra.setdefault("plan", {})
        extra.setdefault("verify", {})
        extra["version"] = []
        extra["change"] = {}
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
            elif extra is not None and t == "version":
                extra["version"].append(r)
            elif extra is not None and t == "change":
                extra["change"].setdefault(r["id"], {}).update(r)
            elif extra is not None and t in ("outcome", "plan", "verify"):
                extra[t].setdefault(r["session"], {}).update({f: v for f, v in r.items() if f not in ("type", "session")})
    return sessions, verdicts, notes


def append(c, records):
    if not records:
        return
    c["data"].mkdir(parents=True, exist_ok=True)
    with store_file(c).open("a") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def prompt_text(ref, cwd, prompts):
    """The start prompt's text, or None (no prompt file, or no longer on this machine)."""
    if not ref:
        return None
    p = Path(ref).expanduser()
    for cand in (p, Path(cwd or ".") / p, prompts / p.name):
        try:
            if cand.is_file():
                return cand.read_text(errors="replace")[:20_000]
        except OSError:
            continue
    return None


def budget_of(ref, cwd, prompts):
    m = BUDGET.search(prompt_text(ref, cwd, prompts) or "")
    return int(m.group(1)) if m else None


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


def latest_version(log, host, until=float("inf")):
    """The last version logged on a machine up to a time; of two in the same second, the one written later."""
    before = [r for r in log if r.get("host") == host and ts_of(r["ts"]) <= until]
    return sorted(before, key=lambda r: ts_of(r["ts"]))[-1]["version"] if before else None


def log_version(c, log):
    """Append a version record when flow.md's version differs from the last one logged on this machine."""
    try:
        with (FLOW_ROOT / "flow.md").open() as fh:
            m = VERSION.search(fh.readline())
    except OSError:
        return
    if m and m.group(1) != latest_version(log, HOST):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        append(c, [{"type": "version", "version": m.group(1), "ts": now, "host": HOST}])


def version_of(s, log):
    """The flow version live on the session's machine when it started (it read those rules), or None."""
    return latest_version(log, s.get("host"), ts_of(s["start"])) if s.get("start") else None


def subagents_of(path):
    """Subagents of a session (<session>/subagents/agent-*.jsonl): count, tokens processed (input + cache +
    output over every reply) and {model: subagents} by each subagent's most used model."""
    n, tokens, models = 0, 0, collections.Counter()
    for f in sorted((path.parent / path.stem / "subagents").glob("agent-*.jsonl")):
        n += 1
        used = collections.Counter()
        for line in f.read_text(errors="replace").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = r.get("message") if isinstance(r, dict) and r.get("type") == "assistant" else None
            if isinstance(msg, dict) and msg.get("usage"):
                tokens += measure.ctx_tokens(msg["usage"]) + int(msg["usage"].get("output_tokens") or 0)
                if msg.get("model") and not msg["model"].startswith("<"):
                    used[msg["model"]] += 1
        if used:
            models[used.most_common(1)[0][0].replace("claude-", "")] += 1
    return {"sub_n": n, "sub_tokens": tokens, "sub_models": dict(models)}


def record_of(path, c, cwd=None):
    s = measure.parse_session(path, c["projects"])
    s.pop("models", None)
    where = s.pop("cwd")
    root = Path(where) if where else None
    files = []
    for f in s.pop("edited", []):
        with contextlib.suppress(ValueError, TypeError):
            files.append(str(Path(f).relative_to(root)))  # repo-relative: merges across machines
    s.update(type="session", session=path.stem, size=path.stat().st_size, host=HOST, repo_id=repo_id(where),
             budget=budget_of(s["start_ref"], cwd or (c["projects"] / (s["repo"] or "")), c["prompts"]),
             adopted=bool(root and (root / "progress.json").is_file()), files=sorted(files), **subagents_of(path))
    return s


def ingest(c, days=60, skip=None):
    sessions, _, _ = load(c)
    cutoff = time.time() - days * 86400
    new = []
    for f in sorted(c["root"].glob("*/*.jsonl")):
        st = f.stat()
        old = sessions.get(f.stem, {})
        if f.stem == skip or st.st_mtime < cutoff or (old.get("size") == st.st_size and "ref_from" in old):
            continue  # records written before v3.5 lack "ref_from" (v3.4: corrections): measured again once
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


# ---------- outcome ----------
def ts_of(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def git_commits(cwd, since):
    """[(unix time, {repo-relative files})] of commits on any ref since `since`, or None when git fails."""
    try:
        r = subprocess.run(["git", "-C", str(cwd), "log", "--all", f"--since={since}", "--name-only", "--format=@%ct"],
                           capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    out = []
    for line in r.stdout.splitlines():
        if line.startswith("@") and line[1:].isdigit():
            out.append((int(line[1:]), set()))
        elif line.strip() and out:
            out[-1][1].add(line.strip())
    return out


def own_commits(s, later, commits):
    """File sets of the commits in the session's own window: its start to the next session's start, at most
    COMMIT_WINDOW_H after its end."""
    if not (commits and s.get("start") and s.get("end")):
        return []
    stop = ts_of(s["end"]) + COMMIT_WINDOW_H * 3600
    if later and later.get("start"):
        stop = min(stop, ts_of(later["start"]))
    return [fs for t, fs in commits if ts_of(s["start"]) <= t <= stop]


def outcome_of(s, nxt, commits, now, after=None):
    """{"committed", "reworked"}: True, False, None (undecidable, never counted as yes) or "pending" (may still
    change: commit window open, git unavailable, no later session yet). nxt = the next session, after = the one after."""
    edited = set(s.get("files") or [])
    start, stop = ts_of(s["start"]), ts_of(s["end"]) + COMMIT_WINDOW_H * 3600
    own = own_commits(s, nxt, commits)
    if own or any(start <= t <= stop and fs & edited for t, fs in commits or []):
        committed = True
    elif commits is None or now < stop:
        committed = "pending"
    else:
        committed = False if edited else None
    if nxt is None:
        return {"committed": committed, "reworked": "pending"}
    mine = edited.union(*own) - STATE_FILES
    theirs = set(nxt.get("files") or []).union(*own_commits(nxt, after, commits)) - STATE_FILES
    fix = nxt.get("fix_ask")  # True, False, or None when its first prompts cannot tell
    still_open = after is None and nxt.get("end") and now < ts_of(nxt["end"]) + COMMIT_WINDOW_H * 3600
    if nxt.get("end") and now < ts_of(nxt["end"]) + LIVE_H * 3600:
        reworked = "pending"
    elif fix is False or mine & theirs:
        reworked = fix
    elif commits is None or still_open:
        reworked = "pending"  # the next session's files may still arrive with its commit
    else:
        reworked = False if mine and theirs else None
    return {"committed": committed, "reworked": reworked}


def settle_outcomes(c, cwd, sessions, outcomes, days=14):
    """Append outcome records for this repo's recent sessions whose committed/reworked became known."""
    repo = repo_id(cwd) or measure.repo_of(cwd, c["projects"])
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    mine = sorted((s for s in sessions.values() if key_of(s) == repo and s.get("ctx_end") and s.get("start")
                   and (s.get("end") or "")[:10] >= since), key=lambda s: s["start"])
    known = {sid: o if o.get("rule") == OUTCOME_RULE else {} for sid, o in outcomes.items()}
    todo = [i for i, s in enumerate(mine) if len(known.get(s["session"], {}).keys() & {"committed", "reworked"}) < 2]
    if not todo:
        return 0
    commits = git_commits(cwd, mine[todo[0]]["start"])
    now, new = time.time(), []
    for i in todo:
        sid = mine[i]["session"]
        nxt, after = (mine[i + 1:i + 3] + [None, None])[:2]
        o = outcome_of(mine[i], nxt, commits, now, after)
        settled = {f: v for f, v in o.items() if v != "pending" and f not in known.get(sid, {})}
        if settled:
            settled["rule"] = OUTCOME_RULE
            outcomes.setdefault(sid, {}).update(settled)
            new.append({"type": "outcome", "session": sid, **settled})
    append(c, new)
    return len(new)


def settle_local(c, sessions, outcomes, days):
    """Settle every adopted repo found on this machine, not only the one a session starts in."""
    for f in sorted(c["projects"].glob("*/progress.json")):
        settle_outcomes(c, f.parent, sessions, outcomes, days)


def review_line(sessions, notes, now=None):
    """In the flow repo: the review is due when the data suffice, not on a calendar date."""
    now = now or dt.datetime.now()
    last = max((n.get("ts") or "" for n in notes if (n.get("text") or "").startswith("review:")), default="")
    days = (now - dt.datetime.fromisoformat(last)).days if last else None
    new = sum(bool(s.get("adopted")) and (s.get("end") or "") > last for s in sessions.values())
    if (days is None or days >= REVIEW_DAYS) and new >= REVIEW_SESSIONS:
        since = f"{days} days since the last review note" if last else "no review note yet"
        return f"[flow] review ready: {new} new adopted sessions, {since}: run /flow-review."
    return ""


# ---------- hooks ----------
def hook_session_start(c, payload):
    if payload.get("source") == "compact":
        return ""
    sid, cwd = payload.get("session_id"), payload.get("cwd") or os.getcwd()
    ingest(c, skip=sid)
    extra = {}
    sessions, verdicts, notes = load(c, extra)
    log_version(c, extra["version"])
    settle_outcomes(c, cwd, sessions, extra["outcome"])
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
    with contextlib.suppress(OSError):
        if Path(cwd).resolve() == FLOW_ROOT.resolve():
            out.append(review_line(sessions, notes))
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
    return "\n".join(x for x in out if x)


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
    ctx, out = tail_ctx(path), []
    if ctx >= c["limit"]:
        out.append(f"[flow] context {k(ctx)} >= {k(c['limit'])}: finish the current step only, then tell the user "
                   "to run /end (or this repo's end skill) and continue in a new session.")
    elif ctx >= c["soft"]:
        out.append(f"[flow] context {k(ctx)} >= {k(c['soft'])}: close the current step, start no new unit, "
                   "prepare /end (handoff on the next unit).")
    subs = len(list((Path(path).parent / Path(path).stem / "subagents").glob("agent-*.jsonl")))
    if subs > SUB_MAX:
        out.append(f"[flow] {subs} subagents in this session, above {SUB_MAX}: start no more, do the rest in the "
                   "main session or hand it off.")
    return "\n".join(out)


# ---------- report ----------
def med(xs):
    return int(statistics.median(xs)) if xs else 0


def stale_outcome(o):
    return bool(o) and o.get("rule") != OUTCOME_RULE


def known(ss, extra, field):
    """The settled values of a field; one settled by an older rule is unknown, never counted."""
    found = [extra["outcome"].get(s["session"]) or {} for s in ss]
    return [o[field] for o in found if o.get(field) is not None and not stale_outcome(o)]


def group_line(name, ss, verdicts, extra, limit, flag=True):
    vs = [verdicts[s["session"]]["verdict"] for s in ss if s["session"] in verdicts]
    yes = vs.count("yes") / len(vs) if vs else None
    com, rew = known(ss, extra, "committed"), known(ss, extra, "reworked")
    closed = sum(bool(s.get("close")) or s["session"] in verdicts for s in ss) / len(ss)
    flags = []
    if yes is not None and len(vs) >= 2 and yes < YES_MIN:
        flags.append(f"done {yes:.0%} < {YES_MIN:.0%}")
    if med([s["ctx_end"] for s in ss]) >= limit:
        flags.append("median context over limit")
    if len(com) >= OUTCOME_MIN_N and sum(com) / len(com) < COMMITTED_MIN:
        flags.append(f"committed {sum(com) / len(com):.0%} < {COMMITTED_MIN:.0%}")
    if len(rew) >= OUTCOME_MIN_N and sum(rew) / len(rew) > REWORKED_MAX:
        flags.append(f"reworked {sum(rew) / len(rew):.0%} > {REWORKED_MAX:.0%}")
    flags = flags if flag else []
    line = (f"{name}\tn {len(ss)}\tverdicts {len(vs)} (yes {vs.count('yes')}, no {vs.count('no')}"
            + (f", partial {vs.count('partial')} (before v3.3)" if "partial" in vs else "") + ")"
            f"\ttools med {med([s['tools'] for s in ss])}"
            f"\tctx end med {k(med([s['ctx_end'] for s in ss]))}\tclosed or judged {closed:.0%}"
            f"\tinterrupts {sum(s.get('interrupts', 0) for s in ss)}\tcommitted {sum(com)}/{len(com)}"
            f"\treworked {sum(rew)}/{len(rew)}"
            f"\tby check {sum(verdicts[s['session']].get('by') == 'check' for s in ss if s['session'] in verdicts)}"
            f"\tctx end > limit {sum(s['ctx_end'] >= limit for s in ss) / len(ss):.0%}")
    return ("REVIEW " if flags else "") + line + (f"\t[{'; '.join(flags)}]" if flags else "")


def plan_cap(units):
    """Context the plan allows the main session: the start plus its own units' caps (a subagent unit costs only its summary)."""
    return CTX_START + (sum(SIZES[u["size"]] for u in units if u.get("exec") != "sub") or SIZES["S"])


def sizing_lines(ss, extra):
    plans = {s["session"]: extra["plan"][s["session"]] for s in ss if extra["plan"].get(s["session"], {}).get("units")}
    planned = [s for s in ss if s["session"] in plans]
    units = [u for s in planned for u in plans[s["session"]]["units"]]
    done = sum(min(plans[s["session"]].get("done") or 0, len(plans[s["session"]]["units"])) for s in planned)
    within = sum(s["ctx_end"] <= plan_cap(plans[s["session"]]["units"]) for s in planned)
    by_size = collections.defaultdict(list)
    for s in planned:
        main = [u["size"] for u in plans[s["session"]]["units"] if u.get("exec") != "sub"] or ["S"]
        by_size[max(main, key=lambda z: SIZES[z])].append(s["ctx_end"])
    subs = [s for s in ss if s.get("sub_n")]
    rest = [s for s in ss if not s.get("sub_n")]
    models = collections.Counter()
    for s in subs:
        models.update(s.get("sub_models") or {})
    return [f"### sizing and delegation (units: {', '.join(f'{z} < {k(v)}' for z, v in SIZES.items())}, start {k(CTX_START)}, L split first)",
            f"planned sessions {len(planned)}/{len(ss)}\tunits done {done}/{len(units)}"
            f"\tdelegated units {sum(u.get('exec') == 'sub' for u in units)}"
            f"\tctx end within plan {within}/{len(planned)}"
            f"\tctx end med by largest main unit {', '.join(f'{z} {k(med(v))} (n {len(v)})' for z, v in sorted(by_size.items())) or '-'}"
            f"\tsubagents {sum(s['sub_n'] for s in subs)} in {len(subs)} sessions"
            f"\tsubagent tokens med per session {k(med([s.get('sub_tokens', 0) for s in subs]))}"
            f"\tmodels {', '.join(f'{m}:{n}' for m, n in models.most_common(3)) or '-'}"
            + "".join(f"\t{f} with/without subagents {sum(known(subs, extra, f))}/{len(known(subs, extra, f))} vs "
                      f"{sum(known(rest, extra, f))}/{len(known(rest, extra, f))}" for f in ("committed", "reworked"))]


def retro_due(s, verdict=None, plan=None):
    """Why the session's /end runs a retro (deterministic, ADR 0005): interrupts, correction requests, done-when
    verdict no, planned units not completed. [] = smooth session: no retro, no extra question."""
    why = [f"{f} {s[f]}" for f in ("interrupts", "corrections") if s.get(f)]
    if (verdict or {}).get("verdict") == "no":
        why.append("verdict no")
    units, done = (plan or {}).get("units") or [], (plan or {}).get("done")
    if units and done is not None and done < len(units):
        why.append(f"units done {done}/{len(units)}")
    return why


def problem_notes(notes):
    """The notes about problems: not the review and prompt logs."""
    return [n for n in notes if not (n.get("text") or "").startswith(("review:", "prompt:"))]


def note_words(text):
    """The words that name a note's problem, cut to 6 letters so that word forms meet."""
    return {w[:6] for w in re.findall(r"[a-z]{3,}", NOTE_TAG.sub("", text or "").lower()) if w not in COMMON}


def overlap(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def seen_before(notes, text, repo, sid):
    """The most similar note another session left in the same repo, or None."""
    words = note_words(text)
    best = max(((overlap(words, note_words(n.get("text"))), n) for n in problem_notes(notes)
                if n.get("repo") == repo and not (sid and n.get("session") == sid)), key=lambda x: x[0], default=(0, None))
    return best[1] if best[0] >= SEEN_SIM else None


def add_note(c, text, sid, repo, ts):
    """Store a note; returns the "seen before" line when an earlier session of the repo already noted the problem."""
    old = seen_before(load(c)[2], text, repo, sid) if problem_notes([{"text": text}]) else None
    append(c, [{"type": "note", "text": text, "ts": ts, "host": HOST, "session": sid, "repo": repo}])
    return f"seen before: {(old.get('ts') or '')[:10]} {old['text'][:NOTE_CHARS]}" if old else ""


def notes_list(c, cwd, top):
    """This repo's notes, newest first, copies merged into the newest one, within NOTES_BYTES. "" without notes."""
    repo = repo_id(cwd) or measure.repo_of(cwd, c["projects"])
    rows = []  # [note, words, times seen]
    mine = [n for n in problem_notes(load(c)[2]) if n.get("repo") == repo]
    for n in sorted(mine, key=lambda n: n.get("ts") or "", reverse=True):
        words = note_words(n.get("text"))
        twin = next((r for r in rows if overlap(words, r[1]) >= DUP_SIM), None)
        if twin:
            twin[2] += 1
        else:
            rows.append([n, words, 1])
    out, size = [], 0
    for n, _, times in rows[:top]:
        line = f"- {(n.get('ts') or '')[:10]} {f'(x{times}) ' if times > 1 else ''}{n['text'][:NOTE_CHARS]}"
        size += len(line.encode()) + 1
        if size > NOTES_BYTES:
            break
        out.append(line)
    return "\n".join(out)


def repeated_sessions(notes):
    """(sessions with a note, those whose note an earlier session of the repo had already left)."""
    noted, again, earlier = set(), set(), []
    for n in sorted(problem_notes(notes), key=lambda n: n.get("ts") or ""):
        if n.get("session"):
            noted.add(n["session"])
            if seen_before(earlier, n["text"], n.get("repo"), n["session"]):
                again.add(n["session"])
        earlier.append(n)
    return noted, again


def candidate(c, cwd, scope, match, cost, lines):
    """The retro filter: how many earlier sessions noted the same problem, what it cost now, how small the fix is."""
    pat, cur = re.compile(match, re.I), session_id(c, "latest", cwd)
    notes = [n for n in problem_notes(load(c)[2]) if n.get("session") != cur]
    hits = [n for n in notes if pat.search(n.get("text") or "")]
    if len(notes) >= BROAD_MIN_N and len(hits) > BROAD * len(notes):
        raise ValueError(f"pattern matches {len(hits)} of {len(notes)} notes: name the problem more narrowly")
    seen = 1 + len({n.get("session") or n.get("ts") for n in hits})
    if seen < SEEN_MIN and cost < COST_MIN[scope]:
        word = "drop"
    else:
        word = "propose (FLOW)" if seen >= SEEN_MIN and cost >= COST_MIN["flow"] and lines <= MARK_LINES else "propose"
    out = [f"candidate: {word} · seen in {seen} session{'s' if seen > 1 else ''} · cost {cost} calls · {lines} lines"]
    if hits:
        out.append("same problem? If not, narrow --match and run again:")
        out += [f"- {(n.get('ts') or '')[:10]} {n['text'][:160]}" for n in hits[-6:]]
    return "\n".join(out)


def metric_of(name, ss, verdicts, extra, notes):
    """(value, sessions where it is known) of a change's metric over some sessions."""
    if name in ("ctx", "tools"):
        xs = [s["ctx_end" if name == "ctx" else "tools"] for s in ss]
        return (statistics.median(xs) if xs else None), len(xs)
    if name == "done":
        xs = [verdicts[s["session"]]["verdict"] == "yes" for s in ss if s["session"] in verdicts]
    elif name == "within":
        plans = [(s, extra["plan"].get(s["session"], {}).get("units")) for s in ss]
        xs = [s["ctx_end"] <= plan_cap(u) for s, u in plans if u]
    elif name == "rules":
        ruled = {n.get("session") for n in notes if (n.get("text") or "").startswith("lesson: applied rule")}
        xs = [s["session"] in ruled for s in ss]
    elif name == "repeat":
        noted, again = repeated_sessions(notes)
        xs = [s["session"] in again for s in ss if s["session"] in noted]
    else:
        xs = known(ss, extra, name)
    return (sum(xs) / len(xs) if xs else None), len(xs)


def moved(name, old, new):
    """better, same or worse, by the metric's own direction."""
    gap = new - old if name not in ("ctx", "tools") else (new - old) / (old or 1)
    return "same" if abs(gap) < SAME else "better" if gap * METRICS[name] > 0 else "worse"


def changes_lines(c, sessions, verdicts, extra, notes):
    """Each open change on the number it should move: the sessions before it, those after it and, when only some
    prompts use it, with and without it among those after."""
    ss = sorted((s for s in sessions.values() if s.get("adopted") and s.get("ctx_end") and s.get("start")),
                key=lambda s: ts_of(s["start"]))
    out, judged = [], collections.Counter(ch["verdict"] for ch in extra["change"].values() if ch.get("verdict"))
    for cid, ch in extra["change"].items():
        if ch.get("verdict"):
            continue
        m, start = ch["metric"], ts_of(ch["ts"])
        show = lambda v, m=m: "-" if v is None else k(v) if m == "ctx" else f"{v:.0f}" if m == "tools" else f"{v:.0%}"  # noqa: E731
        after = [s for s in ss if ts_of(s["start"]) >= start]
        before = [s for s in ss if ts_of(s["start"]) < start][-max(REVIEW_SESSIONS, len(after)):]
        (old, n_old), (new, n_new) = (metric_of(m, x, verdicts, extra, notes) for x in (before, after))
        ready = n_new >= REVIEW_SESSIONS and n_old >= REVIEW_SESSIONS
        line = (f"{'JUDGE ' if ready else ''}{cid} v{ch.get('version')}: {ch['text']}\t{m} {show(old)} (n {n_old}) → "
                f"{show(new)} (n {n_new})\t{moved(m, old, new) if ready else f'wait: {n_new}/{REVIEW_SESSIONS} sessions'}")
        if ch.get("used_if"):
            pat = re.compile(ch["used_if"], re.I)
            use = [s for s in after if pat.search(prompt_text(s.get("start_ref"), c["projects"] / (s.get("repo") or ""),
                                                              c["prompts"]) or "")]
            rest = [s for s in after if s not in use]
            (a, n_a), (b, n_b) = (metric_of(m, x, verdicts, extra, notes) for x in (use, rest))
            line += f"\twith it {show(a)} (n {n_a}), without {show(b)} (n {n_b})"
        out.append(line)
    return [f"## changes (open {len(out)}; judged {', '.join(f'{v} {n}' for v, n in judged.items()) or 'none'}; "
            "before/after, not a controlled test)"] + out


def add_change(c, text, metric, used_if, version):
    """Record a change to flow under the version that carries it; returns its id."""
    re.compile(used_if or "")
    extra = {}
    load(c, extra)
    log_version(c, extra["version"])
    load(c, extra)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if version:
        found = [r["ts"] for r in extra["version"] if r["version"] == version and r.get("host") == HOST]
        if not found:
            raise ValueError(f"version {version} is not in this machine's log")
        ts = found[0]
    cid = f"C{max((int(i[1:]) for i in extra['change']), default=0) + 1}"
    append(c, [{"type": "change", "id": cid, "text": text, "metric": metric, "used_if": used_if, "ts": ts, "host": HOST,
                "version": version or latest_version(extra["version"], HOST)}])
    return cid


def retro_text(why):
    return f"retro: due ({', '.join(why)})" if why else "retro: skip"


def lessons_lines(ss, verdicts, extra, notes):
    """Retro trigger rate over the sessions, then the lesson notes: retros, candidates, applied, by destination."""
    due = sum(bool(retro_due(s, verdicts.get(s["session"]), extra["plan"].get(s["session"]))) for s in ss)
    found = [(n, m) for n in notes if (m := LESSON.match(n.get("text") or ""))]
    applied = sum(m.group(1) == "applied" for _, m in found)
    by = collections.defaultdict(lambda: [0, 0])
    for _, m in found:
        by[m.group(2)][0] += m.group(1) == "applied"
        by[m.group(2)][1] += 1
    share = applied / len(found) if found else 0
    flag = len(found) >= OUTCOME_MIN_N and share < LESSON_ACCEPT_MIN
    line = (f"retro due {due}/{len(ss)} sessions\tretros {len({n.get('session') or n['ts'][:16] for n, _ in found})}"
            f"\tcandidates {len(found)}\tapplied {applied} ({share:.0%})"
            f"\tby destination {', '.join(f'{d} {a}/{n}' for d, (a, n) in sorted(by.items())) or '-'}")
    return [f"## lessons (retro at /end; applied >= {LESSON_ACCEPT_MIN:.0%} of candidates)",
            ("REVIEW " + line + f"\t[applied {share:.0%} < {LESSON_ACCEPT_MIN:.0%}]") if flag else line]


def report(c, days):
    ingest(c)
    extra = {}
    sessions, verdicts, notes = load(c, extra)
    settle_local(c, sessions, extra["outcome"], days)
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    ss = [s for s in sessions.values() if s.get("ctx_end") and (s.get("end") or "")[:10] >= since]
    if not ss:
        return f"no sessions in the last {days} days"
    hosts = collections.Counter(s.get("host") or "?" for s in ss)
    adopted = [s for s in ss if s.get("adopted")]
    out = [f"# flow report, last {days} days, {len(ss)} sessions "
           f"({', '.join(f'{h} {n}' for h, n in hosts.most_common())}), context limit {k(c['limit'])}, "
           f"from _agent/prompts {sum('_agent/prompts/' in (s.get('start_ref') or '') for s in ss)}"]
    stale = collections.Counter(key_of(s) for s in adopted if stale_outcome(extra["outcome"].get(s["session"])))
    if stale:
        out.append(f"outcomes by an older rule, counted as unknown: {sum(stale.values())} "
                   f"session{'s' if sum(stale.values()) > 1 else ''} ({', '.join(f'{r} {n}' for r, n in stale.most_common())})")
    for title, group, flag in (("adopted", adopted, True), ("other", [s for s in ss if not s.get("adopted")], False)):
        out.append(f"## {title} ({len(group)} sessions; {'REVIEW flags' if flag else 'no flags: not in the loop'})")
        if not group:
            continue
        by_repo, by_prompt = collections.defaultdict(list), collections.defaultdict(list)
        for s in group:
            by_repo[key_of(s)].append(s)
            if s.get("start_ref"):
                by_prompt[re.sub(r"_v[\d.]+\.md$|\.md$", "", Path(s["start_ref"]).name)].append(s)
        out.append("### by repo")
        out += [group_line(r, v, verdicts, extra, c["limit"], flag)
                for r, v in sorted(by_repo.items(), key=lambda kv: -len(kv[1]))]
        if flag:
            by_version = collections.defaultdict(list)
            for s in group:
                by_version[".".join((version_of(s, extra["version"]) or "").split(".")[:2])].append(s)  # 3.7.1 with 3.7
            out.append("### by flow version (live when the session started; before/after, not a controlled test)")
            out += [group_line(f"v{v}" if v else "unknown", x, verdicts, extra, c["limit"], flag=False)
                    for v, x in sorted(by_version.items(), key=lambda kv: [int(n) for n in (kv[0] or "0").split(".")])]
            out.append("### by start prompt (version suffix dropped)")
            out += [group_line(p, v, verdicts, extra, c["limit"])
                    for p, v in sorted(by_prompt.items(), key=lambda kv: -len(kv[1]))]
            out += sizing_lines(group, extra)
        out.append("### all")
        out.append(group_line(title.upper(), group, verdicts, extra, c["limit"], flag))
    recent = [n for n in notes if (n.get("ts") or "")[:10] >= since]
    out += lessons_lines(ss, verdicts, extra, recent)
    out += changes_lines(c, sessions, verdicts, extra, notes)
    out += filter(None, [verifier_line(extra)])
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


def verify_text(cwd, s, run):
    """Whether the independent verifier is due (ADR 0008). Tools and repos without progress.json hold no results to ask about."""
    try:
        kind = json.loads((Path(cwd) / "progress.json").read_text()).get("kind", "project")
    except (OSError, ValueError, AttributeError):
        kind = None
    return verifier.text(*verifier.state(cwd, s.get("start"), (run or {}).get("ts"), kind not in (None, "tool")))


def verifier_line(extra):
    runs = [r for r in extra["verify"].values() if "found" in r]
    return (f"verifier: {len(runs)} sessions, {sum(r['found'] for r in runs)} findings, "
            f"{sum(r['kept'] for r in runs)} confirmed") if runs else ""


def now_line(c, cwd):
    f = latest_transcript(c, cwd)
    if not f:
        return "no transcript for this folder"
    s = record_of(f, c, cwd)
    extra = {}
    _, verdicts, _ = load(c, extra)
    why = retro_due(s, verdicts.get(s["session"]), extra["plan"].get(s["session"]))
    return (f"session {s['session']}: {s['tools']} tool calls (budget {s['budget'] or 'none'}), "
            f"{s['prompts']} prompts, {s['interrupts']} interrupts, context {k(s['ctx_end'])} "
            f"(peak {k(s['ctx_peak'])}), {s['compactions']} compactions, {len(s['files'])} files edited, "
            f"{s['sub_n']} subagents ({k(s['sub_tokens'])} tokens), start: {s['start_ref'] or s['start_type']}, "
            f"corrections {s['corrections']} · {retro_text(why)} · {verify_text(cwd, s, extra['verify'].get(s['session']))}")


UNIT = re.compile(r"^([SML])(?::(main|sub))?$")


def parse_units(text):
    """"S,M:sub" -> [{"size": "S", "exec": "main"}, {"size": "M", "exec": "sub"}]; L is refused: split it."""
    units = []
    for tok in filter(None, (x.strip() for x in text.split(","))):
        m = UNIT.match(tok)
        if not m:
            raise ValueError(f"unit {tok!r}: write S or M, optionally :sub or :main")
        if m.group(1) == "L":
            raise ValueError(f"unit {tok!r} is L (more than {k(SIZES['M'])} of context): split it into S/M units")
        units.append({"size": m.group(1), "exec": m.group(2) or "main"})
    if not units:
        raise ValueError("no units")
    return units


def session_id(c, sid, cwd):
    if sid != "latest":
        return sid
    f = latest_transcript(c, cwd)
    return f.stem if f else None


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
    p.add_argument("--by", choices=("check",), default="check", help="the done-when check judges; no check, no verdict")
    p.add_argument("--note", default="")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("plan")
    p.add_argument("session")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--units", help="comma list of S|M[:sub], in order (written by /start)")
    g.add_argument("--done", type=int, help="units completed (written by /end)")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("verified")
    p.add_argument("session")
    p.add_argument("--found", type=int, required=True, help="findings the verifier reported")
    p.add_argument("--kept", type=int, required=True, help="findings confirmed by rerunning their command")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("note")
    p.add_argument("text")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("notes")
    p.add_argument("--cwd", default=os.getcwd())
    p.add_argument("--max", type=int, default=40)
    p = sub.add_parser("candidate")
    p.add_argument("--scope", choices=tuple(COST_MIN), required=True, help="flow: a file every repo uses; repo: this repo only")
    p.add_argument("--match", required=True, help="regex that names the problem in earlier notes")
    p.add_argument("--cost", type=int, required=True, help="tool calls it cost in this session")
    p.add_argument("--lines", type=int, required=True, help="lines the change needs")
    p.add_argument("--cwd", default=os.getcwd())
    p = sub.add_parser("change").add_subparsers(dest="do", required=True)
    q = p.add_parser("add")
    q.add_argument("text")
    q.add_argument("--metric", choices=tuple(METRICS), required=True)
    q.add_argument("--used-if", default="", help="regex on the start prompt: which sessions use the change")
    q.add_argument("--version", default="", help="the logged version that carries it (default: the current one)")
    q = p.add_parser("judge")
    q.add_argument("id")
    q.add_argument("verdict", choices=("keep", "revert", "merge"))
    q.add_argument("--why", required=True)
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
    elif a.cmd in ("verdict", "plan", "verified"):
        sid = session_id(c, a.session, a.cwd)
        if not sid:
            print("no transcript for this folder", file=sys.stderr)
            return 1
        if a.cmd == "verified":
            if not 0 <= a.kept <= a.found:
                print("verified: --kept must be between 0 and --found", file=sys.stderr)
                return 2
            append(c, [{"type": "verify", "session": sid, "ts": ts, "found": a.found, "kept": a.kept}])
            print(f"verifier run for {sid}: {a.found} findings, {a.kept} confirmed")
            return 0
        if a.cmd == "plan":
            try:
                rec = {"units": parse_units(a.units)} if a.units is not None else {"done": a.done}
            except ValueError as e:
                print(f"plan: {e}", file=sys.stderr)
                return 2
            append(c, [{"type": "plan", "session": sid, "ts": ts, **rec}])
            print(f"plan for {sid}: " + (", ".join(f"{u['size']}:{u['exec']}" for u in rec["units"])
                                         if "units" in rec else f"{a.done} units done"))
            return 0
        repo = repo_id(a.cwd) or measure.repo_of(a.cwd, c["projects"])
        append(c, [{"type": "verdict", "session": sid, "verdict": a.verdict, "by": a.by, "ts": ts, "repo": repo,
                       "host": HOST}])
        if a.note:
            seen = add_note(c, a.note, sid, repo, ts)
        print(f"recorded {a.verdict} for {sid}" + (f"\n{seen}" if a.note and seen else ""))
    elif a.cmd == "note":
        seen = add_note(c, a.text, session_id(c, "latest", a.cwd), repo_id(a.cwd) or measure.repo_of(a.cwd, c["projects"]), ts)
        print("noted" + (f"\n{seen}" if seen else ""))
    elif a.cmd == "notes":
        out = notes_list(c, a.cwd, a.max)
        if out:
            print(out)
    elif a.cmd in ("candidate", "change"):
        try:
            if a.cmd == "candidate":
                print(candidate(c, a.cwd, a.scope, a.match, a.cost, a.lines))
            elif a.do == "add":
                print(f"recorded {add_change(c, a.text, a.metric, a.used_if, a.version)}")
            else:
                extra = {}
                load(c, extra)
                if a.id not in extra["change"]:
                    raise ValueError(f"no change {a.id}")
                append(c, [{"type": "change", "id": a.id, "verdict": a.verdict, "why": a.why, "judged": ts}])
                print(f"{a.id}: {a.verdict}")
        except (ValueError, re.error) as e:
            print(f"{a.cmd}: {e}", file=sys.stderr)
            return 2
    elif a.cmd == "budget":
        print(budget_line(c, a.cwd))
    elif a.cmd == "report":
        print(report(c, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
