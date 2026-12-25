# ADR 0006 — Selective retro, and every change to flow assessed

Date: 2026-12-25 · Status: accepted · Amends ADR 0005 (retro) and ADR 0004 (review).

## Context
- The retro applied 47 of 48 candidates, 22 of them as rules: the question to the user filtered nothing, and the rules only grew.
- No change was judged after it was made: sessions did not carry the flow version they ran under.
- A replay bench built to predict the effect of a change was closed without proving one. An effect cannot be measured
  at `/end`: no session has used the change yet.

## Decisions (owner, 2026-12-25)
1. **Versions.** The start hook logs each change of the version in the title of `flow.md`; a session belongs to the version
   live when it started. The report groups by the first two numbers. What changes sessions raises it; measuring alone does not.
2. **Filter by script** (`flow_hook.py candidate`). A change to flow needs the same problem in ≥ 2 sessions or ≥ 10 calls lost
   in this one, at most one per session; a fix local to a repo needs ≥ 2 sessions or ≥ 3 calls. The rest leaves a
   `friction:` note, so a repeat is counted. A pattern matching over a third of the notes is refused.
3. **`(FLOW)`** marks a candidate seen in ≥ 2 sessions, costing ≥ 10 calls, of ≤ 5 lines. It means strong evidence, not proven gain.
4. **Each change is recorded** (`change add`) with the one number it should move and, when only some prompts use it, how to tell them.
5. **Assessed at `/flow-review`**, from 15 sessions on each side: keep, revert or merge. Alone: before/after, and with/without
   when known. Together: by version. A move under 10% counts as none.
6. **Overlaps are read, not measured**: there are too few sessions to estimate how changes interact. Each review merges or
   removes at least one overlapping rule.

## Limits
Before/after with different tasks is not a controlled test. The calls lost are counted by the session itself. Changes of the same
version move the same sessions: only `--used-if` separates them. Thresholds are first guesses, tuned only by `/flow-review`.
