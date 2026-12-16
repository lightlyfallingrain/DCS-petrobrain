---
name: BL-B12 IFF cost after held judgement
description: BL-B12 Amendment 3 judges IFF only on new percepts; k² group border-straddle check found and fixed; old-vs-new bench needs body-layer/data in the git archive
type: project
---

Measured 2026-12-16 (DCS World video game add-on, `feature/bl-b12-iff`, `bench_iff3.py` scenario:
heavy area picture, groups of 5 all moving). Per 1 s poll at n = 50/150/565 contacts:
pre-Amendment-3 10.6/39.6/164.5 ms; now with every contact seen the same; with nobody seen
5.1/15.3/58.1 ms.

The nobody-seen residual is all `evaluate_iff`'s group loop calling `area_at` for every member
of the group **once per member** (k² per group, 565×5 calls per poll). Pre-existing since Stage
5b; **fixed the same day** — group verdict once per group object (not `Group.id`: test groups
share ids). Nobody seen then 1.0/12.4 ms at 50/565.

**How to apply:** if a sortie shows IFF cost now, it is the cues on newly seen contacts. To bench old code on
the same scenario: `git archive <sha> body-layer/src body-layer/tests body-layer/data` into the
scratchpad — `belief.threat` loads `data/threat_envelopes.json` at import and fails without it.
