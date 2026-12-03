---
name: bl-b154-one-law-inventory-findings
description: BL-B154 one flight law (DCS video game add-on) -- what the 2026-12-03 inventory measured from the logs, so a later plan does not re-derive it or assume the opposite: effect matrix is flat with speed, one-step fits work where long models do not, and a stronger stick alone is not shown to stop the sortie 15 pitch-up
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

**How to apply:** when planning BL-B154, read the inventory's sections 4 and 6 before sizing
anything; numpy is in `world-model/.venv`, not system python. Related:
[[a-limiter-is-silent-only-if-replayed]].
