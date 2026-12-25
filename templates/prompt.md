<!-- prompt: <name> v<N> (<YYYY-MM-DD>) -->
# <repo>: <one-line goal>

Goal: <what changes in the repo when this session succeeds>
Done when: <a runnable check: test command, `ls` of an artifact, `grep -c` with the expected count>
Quick check: <build only: a runnable command under 3 min, tests of the files touched + one real run compared with the
  previous result; a change that can alter results adds the case it could break>. It runs between changes; Done when runs once, after the last one
Units: <S|M[:sub], in order; L is split first> · call estimate <N> (from flow_hook.py budget)
  (building a measure, benchmark or judge: the first unit tries it on 1-2 cases and shows that it tells a poor result from a good one, with what was known at the time, and counts how many valid items exist in all; only then build the full suite)
  (making something faster: bringing in gains already proven and looking for new ones are two units; each round of build and measure counts)
Decision at stake: <what the user decides with the result>

Context (read only these, in this order):
- <file:lines or section, never a whole long file>, <fact already verified, with its source>
- Expected values (if any): <absolute path of the script that produced them; from rounded inputs: yes|no>;
  the tolerance is never narrower than the precision they are printed with

Skip: <what not to re-check or re-read>
Constraints: <repo rules that matter for this step>
  (a long run still going when the prompt is written: say so; build the next units' code first, run after)
  (new or changed output layout: first show a mock with real values and get the choice, then build)
  (with subagents: each one integrates and tests in files of its own; the main session reads reports, `git diff --stat` and results, never their files whole)
  (a visual preference: show the result, say how to reach it, and ask which one is wanted, not whether a measure is right)
  (step-by-step instructions for a service: follow the way its documentation recommends today for a new project)
  (choosing a service: for every piece of the chain, give at once the free limit, what happens beyond it, and when it starts to cost)
Previous session: <verdict, calls vs budget, context at end, one lesson>
