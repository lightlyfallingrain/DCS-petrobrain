# BL-21 Mode 1 for the Mi-8: implementation (stages 2a-2f)

Stage 3 (`flight_mode1` in either equipment list) is **not done** — out of scope here, by design.

## U-ID coverage

- **U1 (weight):** not weight-validated; today's values are first-cut at the instant-action
  loadout's own implied weight. Stage 4's own scope.
- **U2 (SAU always on):** confirmed — the law takes no new term; point 1 bench (below) shows the
  Mi-8's own measured settle-to-attitude stacked on the law changes bank overshoot by ≤0.56° and
  adds 0-1 roll-rate reversal, no hand-backs, across heading hold/60° turn/speed/height change at
  100/150/200 km/h.
- **U3/U6 (forward flight first; slow flight untuned but unrefused):** no speed-based refusal
  exists or was added; below-100 km/h values are carried, unverified. Tuning is Stage 4.
- **U4 (sink limit):** mechanism (2c) and values (2f) set: `handback_vrs_sink_mps=4.5`,
  `vrs_speed_source="horizontal"`. Live hover/slow-flight check is Stage 4, by agreement.
- **U5 (rotor ≥88%, no collective cap):** `rpm_zero_pct=90`. Point 4 bench: a pure `line_rpm`
  simulation on the real Mi-8 RPM curve converges the rotor exactly to the chosen set point with
  no undershoot (88→88.0%, 90→90.0%, 92→90.3%... reaching only 0.78-0.80 collective at 91-92);
  a closed-loop toy+law run (climb + banked-turn/pull-out, 100-200 km/h) never saw the rotor
  below 89.3% at any of 88-92. 90 clears with real margin; 91-92 would starve achievable
  collective. Collective itself is never position-capped (rate only).
- **U7 (SAU loss handback):** wired in stage 2d (arg 783, debounced); unchanged here.

## Deviations / limitations

- **Seat args:** the Mi-8 has one measured control-position set, not a pilot/operator split;
  `profiles/mi-8mt.lua` reuses it for both seats (flagged there and in `ai_pilot_wheel`'s lateral
  seat split, both an assumption, not bench-verified per seat).
- **Trace logging (783/870):** still not added to `format_trace_line` — would change the
  Mi-24P's own tested trace line (deferred, stage 2d).
- **`a_p`/`a_r`:** averaged over 100/150/200 km/h from the third flight's SAU-on fit, rad/s²→deg/s²
  (141.0/233.0) — much larger than the Mi-24P's (29/60); point 1's bench shows the law stays
  stable with them, but they are untested against a live aircraft.
- Every other `one_law` cell not called out in `flight_profile.lua`'s own Mi-8 comments is carried
  from the Mi-24P verbatim, unmeasured on the Mi-8.
- `replay_one_law.py --aircraft` covers `run_law`/`run_ground`/`plan_times` and the seat-arg
  affine (collective); the step-report effect-matrix constants stay Mi-24P-only (out of scope).

## Tests / checks

- aircraft-layer `--verify`: full suite green (new: `TestMi8DirectionChain` — bit-exact capture
  and closed-loop collective/pitch direction on the real shipped Mi-8 profile; replay-tool Mi-8
  tests). body-layer `--verify`: full suite green, including the Lua/body equipment-parity test
  against the new `mi-8mt` files.
- Point 1 and point 4 bench scripts (throwaway, per the plan's own evidence model) are not
  committed; their numbers are recorded above.
- Mi-24P fixtures: unchanged at every commit (re-verified after the final stage 2f commit).

## Commits

2a `b7a11b3ea`, 2b `97312e683`, 2c `a3e52d466`, 2d `91507d5a4`, 2e `1b531ad96`, 2f (this one).
