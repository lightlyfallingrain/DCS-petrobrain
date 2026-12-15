---
name: project_bl_b154_amendment4_heading_steering_clean
description: BL-B154 amendment 4 (first real flight of the one law; heading steered by speed vector, SAU deferred as Stage 6a) traced ALIGNED on both per-amendment and whole-plan checks — the real finding was a shared-code defect the plan already disclosed for two sibling mechanisms it didn't fix
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 4 (`b6bbdeb2`, 2026-12-05, after the
first real flight of the law on `test/bl-b154-flight-values`) checked against `plans/flight-law-one-law/alignment.md`'s
OL1-OL22 and `docs/acceptance/2026-12-05-bl-b154-values-flight.md`. Verdict both passes: ALIGNED.

**The three specifically-asked checks all came out clean, and all three were checkable against a formula, not
just prose.** (1) Heading steering by the speed vector (D4-2, `psi_s = psi + beta - beta_rest`) still means
"heading 141 = the nose": `beta_rest` only tracks near rest, so `psi_s` equals the nose's heading whenever the
aircraft is settled, and the plan states plainly that readback/status/in-band flag/yaw-damping all still read the
raw nose — the speed-vector term is scoped to one internal formula (wanted turn rate) only. (2) Stage 6a's SAU
rule matched the user's verbatim words clause by clause (settled-attitude-only, trimmer-or-off while changing, H
heading-only, holds-value-at-switch-on). (3) The full-collective-on-its-stop reading correctly located the real
gap as yaw/pedal authority, not the collective itself, quoting the user's own rule back rather than flagging a
false "sane values" breach.

**The real whole-plan finding: a fix built for one of three sibling mechanisms, with the other two's matching
defect disclosed but left unfixed.** D4-1 fixed a measured defect in the heading reference (it copied the
aircraft's own rate once 5° ahead, stepping the wanted bank 20-25° and carrying the reference past the goal) —
but speed and height share the identical lead-bound code path and, by the plan's own words, "have the same
property." The plan does not hide this (1.14 (3): "a named risk with a bench case"), but the equivalent bench
case for speed/height does not exist yet and their defect is unmeasured, unlike heading's. **This is the right
shape to flag as a whole-plan-check question, not a blocking Finding**: disclosed, scoped, with a stated plan to
test it — the same bar the amendment-3 and lift-vector memory notes have repeatedly treated as acceptable.

**A genuinely new mechanism (`a_lo`, the floor's downward bound) moved in the safe direction and was checked
against the formula, not the plan's description.** The old `a_u* = max(a_u*, a_need)` line could never ask the
collective down, even with zero protective need — a protective-shaped formula silently restricting ordinary
descent at all times, which is itself a CLAUDE.md "a need must be real before it is acted on" violation in the
other direction. The new `a_lo = a_need - a_free * max(0, 1 - a_need/a_ref)` is bounded between `-a_free`
(existing downward cap) and `a_need` itself using only existing constants — full protective strength when needed,
no block when not. Worth remembering as a pattern: a "sane values" gap can look like a mechanism being *too*
restrictive, not just too permissive, and the fix for that is still worth tracing through the formula for new
unbounded terms.

**One finding worth a user question, not blocking:** an ordinary turn's bank cap (45° in the user's own tuning
file, U76 recommends 30° for the next card) can exceed a break's defining 40°. OL16 itself says a break is
distinguished "by targets and the break pace alone," not bank magnitude, so this is not a contradiction of the
goal check — but it is worth asking whether "break" should keep bank as one of its marks regardless.

**How to apply:** when an amendment fixes one of several sibling mechanisms sharing code (here: heading vs.
speed/height references), check whether the plan's own text says the others share the property and what, if
anything, is scheduled to close that gap — a disclosed-but-unfixed sibling defect is the kind of whole-plan
interaction this check exists to surface, even when it is not silent.

**U76-U78 answered same day (`ab831daf`, feature branch): confirms the check rather than changing it.** U77 ("yes
for nose... with cross wind the actual velocity vector may not have the same heading") is the user independently
reaching the same conclusion the formula trace already established — the speed-vector-proximity go criterion was
dropped, nose criteria stand alone. The answer also turned D4-2's open wind risk ("not known whether the exported
sideslip is against the air") into a stated requirement (must be air-relative, never ground track) rather than
closing it — the calm-air gate on every card is unchanged until the wind leg is flown. U76 ("yes, and I can change
tuning.toml to whatever is needed") resolved the break/turn bank Finding by the user choosing to own that
relationship as a tuning decision, not by the tension disappearing. **How to apply:** when a late-arriving user
answer confirms a formula-level trace rather than contradicting it, say so explicitly and move on — don't treat
agreement as requiring new work, but do check whether it converts an open risk into a firmer requirement (here it
did, without closing the risk itself).

Related: [[project_bl_b154_amendment3_measuring_flight_clean]], [[project_bl_b154_whole_plan_self_audited]].
