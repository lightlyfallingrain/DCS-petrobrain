---
name: feedback_measure_flicker_at_outputs_not_edges
description: BL-16 mode 1 — a protection-edge count is not a defect; judge a flicker by the collective (0.5 s-mean reversals, per-step drops) and theta_d/stick steps at edges, compared with the clause-off law on the same runs, and check the off law flickers too (2026-12-01)
metadata:
  type: feedback
---

When a new trigger clause shows many `terrain_binding` edges (the terrain trigger amendment: 46–54
inside a break), count what reaches the outputs, not the edges.

- **The useful metrics.**
  - Reversals of the 0.5 s moving-average collective with a swing over 0.03. This separates a
    frame-rate relay (cosmetic) from low-frequency hunting, which is what the nose follows. The
    sortie 14 wobble was about 0.9 of collective at about 5 s.
  - The largest one-step collective drop, and the collective lowered on bind frames in total.
  - The `theta_d` and stick-output steps on edge frames.
  - Each one with the clause on **and** off, on the same runs.
- **Always also run the off law.** In that review the old capped trigger flickered 12–92 edges
  post-roll-out and in straight protective climbs, and the clause cut those to 1–5. An edge count
  quoted for one variant only reads as a regression when it may be the opposite.
- **Separate "binds for long" from "flickers".** Large collective movement in long continuous
  binds came from protection tracking the grid's stepwise `w_floor`. It was pre-existing,
  identical clause on and off in straight flight, and not the gate.
- **The toy plant's `stick_per_uc = 0`, so it cannot show the nose following the collective.**
  Say so, and put the nose check on the flight card.
- **Root cause of that relay:** fix 3b's released-break cap (`w_ref ≤ max(w + lead, 0)`) and the
  clause pull the same state in opposite directions on alternate frames. When two mechanisms act on
  one reference with opposite signs under complementary gates, expect a period-2 to 4 relay.

**Also: check which formula produced a plan's mutation count.** The plan's "74 edges without
`w_hi`" was the designer's variant A, a different formula, not "the clause minus `w_hi`" (52). Read
the variant builder (`tfix_tools/mk_variant.py`) before calling a mismatch a design difference.

**Why:** the brief said a flicker that "moves the collective or the pitch" is a required fix. Only
the output metrics, against the off law, could tell the relay apart from real hunting.
**How to apply:** for any protective-gate change in `flight_control.lua`. Related:
[[project_bl16_m3_r1_relay_h_bound_asymmetry]], [[feedback_toy_plant_static_measured_hides_floor_crossing]].
