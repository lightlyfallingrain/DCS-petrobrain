---
name: BL-B12 IFF cost after held judgement
description: BL-B12 Amendment 3 judges IFF only on new percepts; residual per-poll cost is evaluate_iff's k² group border-straddle check (area_at per member per member); old-vs-new bench needs body-layer/data in the git archive
type: project
---

Measured 2026-12-16 (DCS World video game add-on, `feature/bl-b12-iff`, `bench_iff3.py` scenario:
heavy area picture, groups of 5 all moving). Per 1 s poll at n = 50/150/565 contacts:
pre-Amendment-3 10.6/39.6/164.5 ms; now with every contact seen the same; with nobody seen
5.1/15.3/58.1 ms.

The nobody-seen residual is all `evaluate_iff`'s group loop calling `area_at` for every member
of the group **once per member** (k² per group, 565×5 calls per poll). Pre-existing since Stage
5b; MONITOR. Fix when wanted: compute sides once per group id per call.

**How to apply:** if a sortie shows IFF cost, start there, not in the cues. To bench old code on
the same scenario: `git archive <sha> body-layer/src body-layer/tests body-layer/data` into the
scratchpad — `belief.threat` loads `data/threat_envelopes.json` at import and fails without it.
