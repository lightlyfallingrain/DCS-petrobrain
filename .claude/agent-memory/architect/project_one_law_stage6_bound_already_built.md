---
name: one-law-stage6-bound-already-built
description: BL-B154 Stage 6 (250 to 280 km/h, DCS video game add-on, 2026-12-08) - the stage's "build" was already one line in step_references; what was missing was tests, the stored goal at a take, and any flight above 251 km/h. Plus two bench traps - a climb at 250+ km/h reaches the collective's top whatever height is asked, and the descent, not the raise, runs control left shortest at speed.
metadata:
  type: project
---

Scoping BL-B154 Stage 6 ("the 280 bound everywhere") found the bound already built: `step_references` in
`flight_law_one.lua` takes the stored speed goal inside `min_take_ias_kmh`..`limits.max_ias_kmh` on every step,
so every source (spoken, take, unpark seed, break, ground's speed lift) is covered by one line. The real gaps
were: no test sets a goal or takes above 280 km/h; the state stores the take's speed (290) while flying 280, and
`in_band_speed` reads the stored one; the trace does not print the goal flown; today's law does not bound a take
at all. The one law had never flown above 251 km/h.

**Why:** a stage row written on day one ("Build: the 280 bound everywhere") reads as work to do long after an
earlier stage built it in passing. Reading the code first turned a design pass into a card plus ~10 lines.

**How to apply:**
- For any later stage row of `plans/flight-law-one-law/plan.md` section 7 (7, 5, 6a, 8), grep the law for the
  mechanism before designing it; then ask the three questions separately: built? tested? flown?
- A bound applied where a value is *read* leaves the *stored* value unbounded; grep every reader of the stored
  field (`in_band_*`, status line, trace) before calling the bound complete.
- Bench traps (`plans/flight-law-one-law/bench/stage6_toy.lua`): at 250 km/h and above any commanded climb,
  even 20 m, takes the collective to its top (the routine 8 m/s is more than the aircraft has), so a raise
  cannot be graded by asking for less height; grade a card by speed instead. And a commanded 100 m descent runs
  control left lower than the climb at every speed (0.66 at 250, 0.57 at 270, 0.53 at 280 km/h on the toy).
- The Stage 0 "stick-held raise at 275 km/h diverges" hazard is about a held control, not about the one law;
  the card guard that fits is order (250, 260, 270), no held or written movement, a trace watch that commands
  the present height, and the user's hand on the collective. Related: [[project_mi24p_pitch_up_is_high_collective]].
