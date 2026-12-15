---
name: removal-stage-count-by-call-graph-and-name-the-lost-fallback
description: BL-B154 Stage 8 (delete the old flight law; DCS video game add-on) -- the plan's "about 1200 lines" was 2950 once counted by a caller table; a removal also deletes a silent fallback and dead tunables across the wire, and a stage switch whose off form reads the removed seam's number has to go with it
type: feedback
---

When planning the removal of a superseded mechanism, count what goes with a caller table and a
reader table per constant, and look for three things the phrase "delete the old one" hides.

**Why:** amendment 17 of `plans/flight-law-one-law/plan.md` (2026-12-15). Earlier amendments carried
"Stage 8 deletes about 1200 lines" forward five times; a 30-line script over `flight_control.lua`
(function -> callers, then profile key -> reading functions) gave 30 functions, about 2950 lines and
86 of 154 profile values. The same pass found, none of them in the stage's one-line description:

1. **The seam was also a fallback.** With the flag present but the new module missing, the take
   silently flew the old law. Removing the seam needs a stated answer for "no law to fly" (here: the
   existing take refusal, a new cause string, nothing new said).
2. **Dead values outlive the code on the other side of a wire.** Three body-layer tunables and four
   `fc_limits` keys were read only by the old law; `defaults.toml` would keep documenting them.
   Removing a tunable can stop the user's own tuning file loading, so it is a user decision.
3. **A stage switch's off form may read the removed thing.** `one_law.slow` off bounds the speed goal
   at `min_take_ias_kmh`, the seam's number; the switch has to go in the same stage.

Also: the "rule count redone" came out as more constants than at the start (about 160 -> 220). Say
that plainly and name the count that answers the goal (the inventory's rules, not the constants).

**How to apply:** on any "remove X" stage, before writing the inventory: (a) caller table of the
file, (b) reader table of every constant, limit and status/trace field, split by "stays" and "goes",
(c) grep every place that tested "which one is active" and ask what each did when the answer was
"neither", (d) record the first bench gate as a digest of the survivor's outputs taken before the
first deletion. Give counts as "counted this pass" and tell the Implementer to re-run the grep.
