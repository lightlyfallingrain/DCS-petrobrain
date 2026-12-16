---
name: iff-bench-scenario-must-produce-verdicts
description: an evaluate_iff benchmark with group members spread over km gives no verdicts (border straddle, by design), so the cue under test never runs — cluster members ≤200 m and assert verdicts/hostile before timing
metadata:
  type: project
---

BL-B12 second batch (2026-12-16, DCS World video game add-on). Timing `belief.iff.evaluate_iff`
with random contact positions over a 16 × 9 km box and groups of 5 consecutive contacts produced
**zero enemy verdicts**: a group whose members lie on different sides of any border, or whose
members' verdicts disagree, gets no verdict at all (Q2), so every per-enemy cue (hostile, pilot
side) was skipped and the timing measured nothing new. A second trap: no group happened to be
within the 2.4 km OP_SPAAG reach, so `hostile` stayed false. A pilot side set on a group's first
member also replaced the in-reach group's verdict.

**How to apply:** cluster group members within ~200 m of a group centre, put one group inside the
envelope under test, keep pilot overrides off that group, and assert `enemy ≥ n/3`, `hostile > 0`
and the pilot count **before** printing any time. The probe failed three times here before the
scenario was right — that is the probe working. Bench kept in session scratchpad only
(`plans/bl-b12-iff/performance.md`, "Second batch", has the numbers).
