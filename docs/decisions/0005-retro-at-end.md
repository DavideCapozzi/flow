# ADR 0005 — Retro at /end on sessions with friction

Date: 2026-12-18 · Status: accepted · Amends ADR 0002 (lessons) and ADR 0004 (review thresholds).

## Context
- The lesson notebooks of v2 collected 16 lessons, none consolidated, and were removed in v3.0. In one
  adopted repo the lessons that had become tests or practices kept working; the one left as prose did not.
- Context files written for agents do not raise task success and cost over 20% more (arXiv 2602.11988);
  small itemised updates with counters work better than rewritten prose (ACE, arXiv 2510.04618).
- A retro run after every session produces rules nobody asked for, and advice written at the end of the
  work is generic; tying each candidate to a moment of the session and letting the user choose avoids it
  (public `retro` skills; the "would the system catch it alone next time?" test of compound engineering).
- Measured: about 30% of working sessions had an interrupt or a correction request; a wider signal
  (context over limit, calls over budget, compactions) hit 56%, too many for an extra question.

## Decisions (owner, 2026-12-18)
1. **Trigger by script.** `retro_due` in `flow_hook.py`: interrupts, correction requests (every free-text
   prompt matching the correction pattern), done-when verdict no, planned units not completed. None →
   `retro: skip` and no question. `now` prints the result; `/end` reads `skills/end/retro.md` only when due.
2. **At most 3 candidates**, each `moment → lesson → destination → file`, filtered by the test above.
3. **Destination by fixed order:** check (test, script) > pointer in a file sessions already read >
   rule in a doc read at review > note for `/flow-review`. Never `CLAUDE.md`, never a new
   `progress.json` field, never a lessons notebook.
4. **The user chooses** in one multiSelect question; flow applies only the chosen ones and logs a
   `lesson: applied|skipped <destination>: <text>` note per candidate.
5. **Measured.** The report's `## lessons` gives the trigger rate, retros, candidates, applied share and
   destinations. Review threshold: applied ≥ 30% of candidates (`LESSON_ACCEPT_MIN`, ≥ 4 candidates);
   below → narrow the trigger or the destinations. Tuned only by `/flow-review`.

## Consequences
Smooth sessions cost nothing; sessions with friction cost one question. Lessons live where the next
session meets them (a failing test, a line in a file it reads), not in text loaded into every context.
