---
name: project_bl_b154_amendment14_descent_rate_gate_vs_bound
description: BL-B154 amendment 14 (slow flight/hover) — U105's added "keep the descent rate within limit" was answered with a height-band gate, not a rate bound; the plan's own gloss claimed an existing mechanism already covers it, but the code structure says otherwise.
metadata:
  type: project
---

Amendment 14 (1.25, Stage 7 slow flight/hover) answered U105 "yes, but keep the descend rate within limit."
D14-7 (the pedal line that lowers the collective near a pedal-exhausted hover) only gates the lowering to
"inside the 10% height band" (`hold` factor) — it names no rate bound. The Decisions block's own main-loop
note asserted this is covered by "the existing sink bound [by speed]... card 12 row B6's 'sink never over
2.5 m/s' is that bound at hover."

Checked against the actual code structure (`flight_law_one.lua:294`-`:313`, `M.collective_rates`): that
function resolves a bound on the collective's own RATE OF CHANGE (min of `left`/`rpm`/`stall` lines, now
plus `line_ped`), computed independently of the height plan's own vertical-rate reference (where the
"sink bound by speed" table actually lives). The pedal line's whole purpose is to override the height
plan's demand when the pedal is exhausted — so it is not routed through, and is not provably bounded by,
that reference's sink-rate table. The 2.5 m/s in card 12 is a flown go-criterion meant to *discover* the
number, not a built bound guaranteeing it.

**Lesson for future amendments in this plan (and elsewhere): when a user's answer adds a qualifier beyond
the recommended text ("yes, but X"), check that X gets its own named constant/mechanism, not just a test
that happens to measure it.** And: when the plan's own prose asserts "mechanism A already covers this,"
trace the actual data-flow (which function reads what, in what order) rather than accepting the assertion
— this plan's own earlier amendments (9, 10, 12a) are full of exactly this kind of claim, and most of them
checked out; this one didn't on inspection.

See also [[project_bl_b154_amendment13_speed_bound_clean]] (the matching, already-disclosed link-dependency
gap for a new spoken line — D14-8's "Unable to maintain hover. Speed six zero." repeats that same
undisclosed-twice pattern for amendment 13's D13-3).
