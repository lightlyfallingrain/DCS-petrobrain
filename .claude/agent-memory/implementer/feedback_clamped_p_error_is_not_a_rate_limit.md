---
name: clamped-p-error-is-not-a-rate-limit
description: BL-16/BL-B150 flight law -- clamping a P term's error as a "rate bound" limits the ask, not the achieved rate, and also cuts the authority that stops the opposite motion; check "silent in passed flights" against the traces first (2026-12-03)
metadata:
  type: feedback
---

DCS World video game add-on. BL-B150 Stage 2a bounded the nose-up rate by clamping the positive
pitch error. Two consequences the plan did not state: the closed loop settles at
`G*k_q/(1+G*k_q)` of the asked rate (about 2 of 6 deg/s), and forward stick already in the trim or
the lead is then only opposed by the rate term while the nose is still falling.

**Why:** the plan called the bound "silent in every flight that passed"; a 40-line script over the
sortie traces showed it would bind in 4-9 % of routine steps. Three closed-loop tests went red for it.

**How to apply:** before building a limiter a plan calls silent, replay its condition over the
existing traces (`docs/acceptance/logs-*`, root checkout). When a toy-plant test goes red, sweep
plant coupling x mechanism on/off before touching it, and check the changed test still catches its
own defect. Related: reviewer's `project_toy_plant_counter_off_pattern`.
