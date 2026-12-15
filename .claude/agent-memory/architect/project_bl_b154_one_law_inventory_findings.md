---
name: bl-b154-one-law-inventory-findings
description: BL-B154 one flight law (DCS video game add-on) -- what the logs measured (inventory 2026-12-03, plan and amendments 1 to 2a 2026-12-04): stick effect grows with load and falls with speed, collective nose effect is delayed and follows angle of attack, one-step fits work where long models do not, control-left replay numbers
metadata:
  type: project
---

DCS World video game add-on. `plans/flight-law-one-law/inventory.md` (2026-12-03) inventories 114
rules outside the core of `flight_control.lua`'s law and measures what an incremental law would need.
No design was chosen there.

Facts a later plan should start from, all measured from the root checkout's logs:

- **A one-step incremental fit works where a multi-second fitted model failed.** Change of angular
  acceleration over 0.18 s against change of the four cockpit controls: pitch R2 0.75-0.87 at
  50-250 km/h, 0.01 at 300. **Corrected 2026-12-04: the "300" result was one file's outliers (a few
  samples over 1000 deg/s2). Per file, the "300" flights (median IAS 273-276) fit like 250: R2
  0.65-0.73. The one-step form holds to about 275 IAS.** The diagnosis's fitted pitch model got 0.4-0.6 and did not carry. So
  logs can check "one step ahead", never ten seconds of a new law.
- **Main effectiveness is flat with speed**: stick 62-68 deg/s2 per 1.0, roll stick 134-160,
  collective 0.5-0.6 g; only pedal to yaw falls (-43 at 50 to about -15 at 200+).
- **`k_lift_ff` (0.05 per g) is about 3 % of the measured collective effect.** The lift vector's
  length barely reaches the collective today; do not describe the present law as "lift vector drives
  the collective".
- **Replay of sortie 15 with gains tied to effectiveness** puts the stick on its stop 0.6-0.9 s
  sooner with the nose still rising 18 deg/s. Not shown to prevent the upset. The lift demand and the
  nose moment have to be solved together.
- Rates are clean (0.06 deg/s noise quiet), command to cockpit control 0.08-0.11 s.

**Why:** the user asked for one law from required changes through the lift vector by deltas, with
cross-axis balancing as part of it ("comes straight from physics"). Two cells have no fixed sign
(collective lowering to pitch; pedal to roll after 2-3 s), which is where anticipation ends.

**Added by the architect pass, 2026-12-04** (`plans/flight-law-one-law/plan.md`, sections 1.10 and 6):

- Sortie 15 began as a lagging stick with authority to spare: the stick that would have held the
  nose was +0.08 to -0.04 for the first 0.8 s of the raise while +0.2 was flown; 0.7-1.0 of forward
  travel was unused until the nose passed -3 deg. The disturbance then grows 0.036 stick per degree
  of angle of attack. First effect of the stick is the same fore and aft (60-70), to 275 IAS.
- Solved-against-pilot movement: stick 0.7-0.8, roll 0.5, collective 0.35, pedal 0.12-0.19. A full
  yaw-acceleration row at speed would move the pedals 5-8 times more than the pilot.
- Law-flown sorties fit a stick effect of 46-57 against the hand-flown 65: unexplained.
- Chosen design: second law in its own file beside today's, flag file before the flight, same three
  functions (init_at_take, update, outputs); danger = control left; U63-U67 open with the user.

**Added by amendment 1, 2026-12-04** (plan sections 1.0, 1.7, 1.7a, 1.8, 6, 8):

- **"Main effectiveness is flat with speed" above is wrong in two ways.** The stick's nose effect
  grows with load, 29 + 30 n deg/s2 (roll stick 60 + 92 n), robust to speed, phase, direction and
  the airframe terms (5.6 sd, block bootstrap by manoeuvre minute); and at 1 g it falls 17 % from
  50 to 275 km/h (69.5 to 57.7). A fixed 65 is at the edge of the toy's stable window at 0.5 g and 2 g.
- The collective's nose effect is **not a first effect**: zero within 0.18 s, arrives 0.3-0.5 s
  after the collective. Its sign and size follow the angle of attack (294 events, +10 at aoa under
  -10 to -5 over +3), a lowering has about a third of a raise's effect, and stick position is
  refuted as the measure. Lowering out of a climb dips the nose (21 of 23 law-flown).
- Load does not explain the law-flown stick gap (10-13 % remains at 1 g); small inputs refuted.
- Exported angle of attack equals nose angle minus flight-path angle of the exported velocity
  (corr 0.9987, sd 0.32 deg, pitch-rate arm 0.0 m): same point, usable. Which point: unknown.
- Control left as one line (rate = 2.67 * (left - 0.4), T_stop 0.7 s, load-scaled cells) binds
  0.00 % in the five passed sorties and lowers from 179.57 s in sortie 15. Resting `left` is only
  0.6-0.8 for 10-33 % of passed flight (the trim stick sits aft), so any "free above" value over
  0.7 would bind: check the resting distribution before moving it.
- Amendment 1a: every collective-ceiling term is a line in its own margin (control left, rotor RPM
  0.8 per % from 88 %, blade stall 0.04 per km/h from 315, engine spool unchanged), smallest wins.
  Control left uses the law's own wanted rate and the nearer stop; the away-from-target sign test is
  for replaying old logs only. Trim pedal by speed, hand-flown: 0.0018 per km/h below 160, 0.0004
  above 125 (R2 0.89 with collective). Rotor RPM % = arg 42 x 110, **calibrated 2026-11-25** (research note
  2026-11-27-mi24p-rotor-engine-limits.md); "unconfirmed" came from a stale code comment, not from the record.
- Process lesson: a "rule with a threshold" and a "no lead" were both in my own first plan although
  the user's words against them were already in the feedback file. Run the two questions of
  section 8 over a flight-law plan before handing it over, not after the user reads the diagrams.

**Added by amendment 2, 2026-12-04** (plan section 1.11; user: gradual on every axis):

- Pilot's collective: 71 % of 265 raises and 78 % of 265 lowerings peak at or under 0.2 /s (cockpit
  units, scale -1 to +1, so 0.2 /s is a tenth of full travel per second). Today's law exceeded
  0.25 /s for 0-7 % of mode-1 time and a nose rate of 6 deg/s for 0-12 %.
- Rotor RPM droop and overspeed follow the **size** of a collective movement, not its rate
  (confounded in the logs). At sustained full collective the rotor sits at 88.9-89.2 %, so a
  low-side zero above 88 % takes full collective away (zero at 90 % binds 6-15 % of mode-1 time).
  Overspeed is real with slow lowerings too (s12b over 101 % for 6 % of the time).
- Pilot's fastest control movements over 0.2 s (99.9th percentile): stick 1.48 /s, roll stick
  2.04 /s, pedal 0.78 /s. Nose changes peaking 4-8 deg/s use 8.9 deg/s2 (median); bank changes
  peaking 12-25 deg/s use 24-30 deg/s2.
- With a 0.2 /s collective pace alone, sortie 15's collective would have been 0.57 where 0.84 was
  flown (open loop): the gradual raise does most of what the fast protective lowering did.
- **When one control's pace changes, check every reference jerk that asks through it.** The
  existing 5 m/s3 jerk asked lift four times faster than a 0.2 /s collective delivers and nose
  five times faster than 6 deg/s; the reference would have run ahead onto the lead bound.
- **A plan that says "bounded" without a number has no bound.** Amendment 2 found "bounded per
  axis" (wanted angular acceleration) and "c_ceiling from section 3" (a position defined only as
  a rate) left open through two amendments.

**Added by amendment 2a, 2026-12-04** (plan section 1.12; user: 5 s stop to stop, no overspeed line,
engine RPM as an input, cyclic "small fast, large gradual"):

- **Collective top pace is 0.4 /s; a routine height change still asks about 0.2 /s** because the
  height reference jerk was deliberately kept at 1.1 m/s3 (lift cell x 0.2 /s). Doubling the jerk
  with the pace would open every small correction at the full pace.
- **At 0.4 /s the pace does not shield sortie 15** (flown raise was about 0.4 /s: 0.79 against 0.85
  at 179.12 s). Amendment 2's "the gradual raise does most of the backstop's work" was true only at
  0.2 /s and is withdrawn. A finding sized off one constant dies with that constant: re-run it.
- **Engine RPM and rotor droop:** hand-flown matched raises give droop per 1.0 raised of 6.4 / 7.4 /
  12.6 / 22.6 % at engine RPM 86+ / 84-86 / 82-84 / under 82 % (n 15 / 9 / 5 / 3); a straight fit
  over all 265 raises finds nothing; engine RPM before a raise correlates 0.85 with collective
  before it. Direction supported, size a first cut (factor 1 at 86 % to 4 at 78.5 %).
- **A slope-only engine factor is silent**: with engines spooled down the rotor is at 96-102 %, so
  the margin to 88 % is 8-14 % and only dividing the whole raise side makes the line predict.
- The engine factor is stricter than today's spool rule (0.1-0.2 /s against 0.2-0.58 /s) and pulls
  against "as quick as he can keep in hand" in one case: pull-out from a descent with ground ahead.
- Today's law reads the 100 % stand-in when the engine RPM read fails (`engine_rpm_valid` is never
  looked at); the new law must treat it as missing.
- Stick: an asked 10 deg nose change is 0.14 of stick over about 0.75 s, fastest 0.54 /s (derived
  from 8 deg/s2 and K_rate 4 /s), inside the pilot's 0.84 s / 0.39-0.66 /s. A bound of 1.0 /s2 on
  the stick's own rate would take 0.77 s for a 0.15 correction against a 0.65 s growth time: not taken.
- Amendment 2 wrote "below its top 0.00 %" for control left where the measured figure was "flown
  raise beyond the line 0.00 %" (left is under 0.6 for up to 2.9 %). Name which of the two a replay
  percentage is.

**How to apply:** when planning BL-B154, read the inventory's sections 4 and 6 before sizing
anything; numpy is in `world-model/.venv`, not system python. Related:
[[a-limiter-is-silent-only-if-replayed]].
