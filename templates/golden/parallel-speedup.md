<!-- golden: parallel speed-up with subagents (2026-12-23)
Use when: a result must appear N times faster, the work splits into parts with separate files, and today's output is the reference.
Not for: an unknown cause (probe first), or one part only (no agents needed).
Evidence: one session, target 10x, reached 15x on the first part; it ran out of context before the other parts. The rules marked [new] come from that and are not proven yet. -->
# <repo>: <what> <N> times faster

<role>You coordinate <n> agents and integrate their work. You are judged on one number: <seconds from the user's action to the visible result>, with the same content.</role>

<goal><The wait for X is at most 1/N of today's; Y and Z use the same method.></goal>

<user_intent><the user's words, verbatim, and the choices already made></user_intent>

<context>
- Split of the time, measured BEFORE writing this prompt: <table: part, seconds today, seconds of a rough draft = lower bound>. Unknown main cost → run two short probes first, do not plan guesses.
- What follows from it: <which part must go, which cannot stay inside the wait>.
- Functions to read, by file and name; what not to read.
- Test data: <path>. [new] Checked before launch to be as large and varied as the briefs ask.
- Reference output of today: <path>.
</context>

<constraints>
- Same content as the reference. [new] Where a brief and the reference disagree, the reference wins, and the agent says so.
- One stopwatch at a time, under a lock (`flock <file>`); checks without a stopwatch run in parallel.
- [new] Each agent owns a list of files, its tests included, and touches no others; shared files belong to the main session.
- [new] The main session stays under the context threshold: it reads reports, `git diff --stat` and results, never whole files of an agent; for a detail it asks the agent.
</constraints>

<steps>
1. **Baseline.** A script that stays in the repo: time of the real product, median of 3, plus a check that the output is complete. It waits for a state, never for a fixed time, and can run one part only. Keep a copy of today's build: every later measure runs old and new one after the other and compares the ratio, because the same machine can be a third slower an hour later.
2. **Common brief** in one file: goal, table of times, rules, how to measure, answer format (≤ 200 words: before/after with the command, visible differences, cases not covered, paths; "it does not work, because" is a useful answer).
3. **Agents in parallel**, one part each, never one hypothesis each. Every task gives: purpose, functions to read, names and in/out of the functions to deliver, target in seconds, edge cases, call cap. Calculation apart from output, so that a script can compare the data with the reference.
   - The strongest model for parts where a wrong number is costly; a smaller one for plumbing.
   - [new] A checker that wrote none of the code starts on the first part ready and is called again for the others.
   - [new] Whoever explains where the time goes works before the builders, or stops when the target is reached.
4. **Integrate each part as it arrives** and measure again in the real product: gains do not add up. Below target → work on the heaviest part left; stop after two attempts in a row that gain less than 10%.
5. **Approval.** Old and new side by side, table of times, defects left; one question. A part not approved goes back to today's version.
6. **Close.** Every check, the measures in the docs, texts that announce old times removed.
Order if the context runs out: <part 1 finished and checked, then part 2, then part 3>.
</steps>

<done_when>
1. <baseline script> on old and new build, one after the other: new at least N times faster, median of 3, output complete.
2. <all the checks> exit 0.
3. The user approved the side-by-side comparison.
Budget: <calls of the main session>, agents not counted.
</done_when>
