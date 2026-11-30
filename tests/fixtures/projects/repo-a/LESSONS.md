# LESSONS — repo-a

- 2026-11-01 · repo-a · s1 · class: network · trigger: curl loop over a public API · evidence: hung on HTTP 500, 120 s · change: curl -sf --max-time 30 · check: grep curl without --max-time → 0 · scope: G · seen: 1 · status: new
- 2026-11-02 · repo-a · s2 · class: state-drift · trigger: handoff · evidence: STATE listed a skill not on disk, 1 session · change: ls every artifact declared done · check: ls block in handoff · scope: G · seen: 1 · status: new
