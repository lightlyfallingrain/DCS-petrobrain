# Implementation — sortie 14 fix 2 (U46, U47) and the s14 review follow-ups (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything below is the simulated
Mi-24P's mode 1 flight-control law in that game. Nothing here controls real hardware.

Spec: `debug-2026-12-01-s14.md`, observation 2. Decisions U46/U47: user, 2026-12-01, *"as
recommeded"* (`docs/acceptance/2026-11-30-sortie-feedback.md`, end of "Sortie 14"). Follow-ups:
`review-2026-12-01-s14-fixes.md`, optional notes 1, 2, 4, 5. Branch `feature/bl16-lift-vector-law`,
base `5c0d7434`. `plan.md` not edited (an architect records U46/U47 there in parallel).

### Implementation Summary

| commit | item |
|---|---|
| `c0f920e5` | U46: the power share eases in from collective 0.8 |
| `c71c1367` | U47: routine acceleration 2.0 → 1.4 m/s² (body-layer and the law) |
| `749e73e9` | review follow-ups: every-bind 3b test, records and comments corrected |

**U46.** `law_power_balance(power_frac, …)` takes a fraction instead of the `power_limited` flag:
`1 − power_frac × (1 − balance)`, where `balance` is the item-2 share as before. At `power_frac` 1
it returns `balance` itself, not `1 − 1 × (1 − balance)`, so the relay is unchanged bit for bit.
`law_update` computes `power_frac`: 1 when `power_limited` (on the stop, or a shortfall lasting
`power_limited_persist_s`); otherwise `clamp((u_c − soft) / (0.999 − soft), 0, 1)` when
`routine_power_soft_collective` < 0.999. New profile constant `routine_power_soft_collective = 0.8`
(source: "climbed 8.5–10.5 m/s at about 200 km/h with the collective at 0.8–0.9, not on the
stop", plan item 2). Sane-values guard: a non-finite value reads as 1.0 (the relay), and a value
below 0.5 is held at 0.5, the note's sane range, so a bad profile entry cannot throttle every
acceleration. `power_limited` stays a flag for the governor and the feed-forward gate. Hand
profiles in both test files get 1.0.

**U47.** body-layer `MAX_ACCEL_MPS2` 2.0 → 1.4 (`tuning.real`, bounds 0.1–5.0 unchanged); law
`speed_accel_cap_mps2` 1.9 → 1.4. The `#:` comment's first sentence now says it caps slowing
down too and what 1.4 corresponds to. Rendered `defaults.toml` line, read after regeneration:

> `# The speed channel's own along-track acceleration ceiling, m/s^2, for slowing down as well as speeding up: higher means a steeper nose and a faster speed change, and past what the aircraft has it costs height; 1.4 is close to the 1.3 the Mi-24P delivered level in DCS near full collective.`

**Does `MAX_ACCEL_MPS2` set the deceleration too? Yes.** `law_speed_shaper` clamps `dv_ref` to
`[−dv_cap, dv_cap_up]` with `dv_cap = min(limits.max_accel_mps2, dv_ref_ceiling)`, and `a_ref_v`
to `±speed_accel_cap` (`flight_control.lua`, `law_speed_shaper`). Both limits are symmetric. Not
split: nothing broke. What 250 → 150 (nose-up) does is in the table below.

### Toy plant, before and after

`_S12_PLANT_LUA`, level at 150 m, the four plants of the note's table. "Switches" = the share
crossing below/above 1; "step" = the largest one-law-step change of the share; time = first
within 5 km/h of the goal. Scratch probe, not committed.

**Level 150 → 240 km/h**

| plant | law | switches | step | nose (min) | lowest h | highest `u_c` | time |
|---|---|---|---|---|---|---|---|
| shipped | base, 2.0 | 2 | 0.80 | −13.0° | 128.4 | 1.000 | 25.7 s |
| | U46, 2.0 | 2 | 0.007 | −13.0° | 129.3 | 0.887 | 25.4 s |
| | **U46+U47, 1.4** | 2 | 0.004 | **−10.0°** | **134.6** | 0.818 | 28.4 s |
| `k_up` 7 | base, 2.0 | **10** | 0.80 | −12.7° | 123.3 | 1.000 | 31.4 s |
| | U46, 2.0 | 2 | 0.030 | −12.7° | 127.1 | 0.977 | 32.5 s |
| | **U46+U47, 1.4** | 2 | 0.010 | **−9.4°** | **129.1** | 0.938 | 34.0 s |
| `k_up` 7, 2 s lag | base, 2.0 | **10** | 0.80 | −12.9° | 122.6 | 1.000 | 32.5 s |
| | U46+U47, 1.4 | 2 | 0.011 | −9.5° | 128.6 | 0.938 | 34.5 s |
| same, collective pitches the nose | base, 2.0 | 6 | 0.80 | −12.3° | 119.3 | 1.000 | 30.7 s |
| | U46+U47, 1.4 | 2 | 0.016 | −9.3° | 127.6 | 0.983 | 34.7 s |

**Level 250 → 150 km/h (nose-up)** — the share never acts (deceleration), so U46 changes nothing
here; U47 does:

| plant | law | nose (max) | balloon (highest h) | lowest h | time |
|---|---|---|---|---|---|
| shipped | base / U46, 2.0 | +14.6° | 174.9 | 145.7 | 26.3 s |
| | **U46+U47, 1.4** | **+8.0°** | **159.5** | 143.4 | 30.9 s |
| collective pitches the nose | base / U46, 2.0 | +15.9° | 190.7 | 145.9 | 13.2 s* |
| | U46+U47, 1.4 | +8.3° | 161.8 | 140.6 | 32.7 s |

\* passes through the 5 km/h window early on an overshoot.

So, in the log for 250 → 150: the peak nose-up roughly halves (14.6° → 8.0°), the balloon drops
from about +25 m to about +10 m, and it takes about 4.5 s longer.

### Tests

- `test_level_acceleration_does_not_switch_the_power_balance_on_and_off`: strict xfail removed;
  passes (10 → 2 switches).
- `test_level_acceleration_eases_the_power_share_in_without_a_step` (new): largest one-step change
  of the share ≤ 0.1, and the balance did act (min share < 0.9). Red on the pre-U46 law (0.8).
- `test_power_soft_collective_off_restores_the_relay` (new): hand profile with item 2's balance
  on, `k_up` 4 so the relay fires. Digest recorded against `5c0d7434` (`e921566d…`) equals the
  new law's at 1.0. Sensitivity: min share 1.0 changes it (so the relay fires in the scenario),
  and so does soft 0.8.
- `test_a_non_finite_soft_collective_is_the_relay[0/0, 1/0, -1/0]` (new). Without the finite
  guard (mutant), `-1/0` changes the digest. NaN would pass even unguarded, because the
  comparison `soft < 0.999` is false for NaN.
- `test_a_soft_collective_below_half_travel_is_held_at_half` (new). Red with the clamp removed
  (mutant).
- `TestS12ClimbAndSpeedTogether::test_balance_table`: `limited` column → `power_frac`, plus 0.5
  rows (0.6, 0.75 and 1.0 by hand), a NaN fraction (→ 1) and 2.0 (read as the stop).
- `test_floor_protection_in_a_break_from_a_real_sink_starts_level` (review note 4): now checks
  `w_ref ≤ max(w_before + lead, 0) + 0.5` at every one of the 20 binds (worst 0.033; 12.0 without
  3b), and requires ≥ 1 bind sinking faster than the lead (19 here). With the extra sink removed
  the scenario has 0 binds. The old check then passed vacuously at −99; the new one fails.

**Re-recorded:** `_BL_B147_GOLDEN_LINES` (shipped profile) at U47 only. It first diverges at
sample 8, the speed change. No keys were added or removed. The 45 changed keys are listed in the
`c71c1367` commit message. No off-switch digest changed: they all run on the hand profile.

### Checks

aircraft-layer, after each commit (main checkout's venv; worktree has none):
- ruff format --check: pass (92 files)
- ruff check src tests: pass
- mypy src (strict): pass (29 files)
- luac5.1 -p, every `dcs-export/*.lua` and `dcs-export/Petrobrain/*.lua`: pass
- pytest tests -q -n auto: 1623 passed, 1 xfailed (review-2026-12-01 finding 2) after U46, U47
  and the follow-ups.

body-layer, after U47:
- ruff format --check: pass (236 files); ruff check: pass; mypy src: pass (96 files)
- pytest (`-m "not slow"`) on test_flight_control, test_body_flight_control,
  test_flight_authority, test_rules_flight_actions, test_tuning, test_tuning_defaults_toml,
  test_tuning_comment_renders, test_generate_defaults_first_sentence: 267 passed. Collect-only
  smoke over the whole suite: 3958 collected. Imports confirmed to resolve to the worktree's `src`.

### Lua locals (`luac5.1 -l -l`)

| function | base `5c0d7434` | now |
|---|---|---|
| main chunk | 168 | 168 (of 200) |
| `law_update` | 141 | 143 (`power_frac`, `soft`) |
| `law_altitude_shaper` | 69 | 69 |
| `law_speed_shaper` | 24 | 24 |
| `law_power_balance` | 11 | 12 |

### Notable Discoveries

- **Q2 (`w_target` yardstick), not in scope; what I saw.** As the note predicted, the share is in
  effect `1 − 0.8 × power_frac`. In the shipped plant at 1.4 the collective tops out at 0.82, so
  the share barely acts (min 0.93). In the weakest plant (collective pitches the nose, 2 s lag) a
  **slow, smooth swing remains**: the share runs 0.3 ↔ 0.78, the nose −9° ↔ −4°, about 10 s per
  cycle, two cycles. The relay's step is gone, but the loop the note describes (sink → collective
  up → share down → nose up → climb) can still oscillate gently when the plant is this weak. If
  DCS still nods after this fix, Q2's yardstick is the next lever, before Q4.
- **Q4 (return jerk), not in scope.** It did not show as a separate effect. In the shipped plant
  the nose comes back from −10° to −3.7° over about 6 s, once.
- **The wire limit is the lever that sets the acceleration, not the law's cap.** With the law at
  1.4 and the wire left at 2.0, the shipped plant flies −13.0° and reaches 240 in 25.5 s,
  identical to before U47. So a pilot who sets `MAX_ACCEL_MPS2` back to 2.0 in `tuning.toml` gets
  most of the old acceleration back, and the law's cap alone would not have tamed it.
  **Cross-key coupling, not guarded** (two subprojects, and aircraft-layer has no tuning loader):
  `speed_accel_cap_mps2` (Lua profile) is meant to equal `MAX_ACCEL_MPS2` (body tuning). Each is
  within its own bounds, and tuning one does not move the other.
- **A height overshoot after the acceleration ends, present before these changes too.** Shipped
  plant: highest point 164.7 m (base) and 162.7 m (U46+U47) after a 150 m level acceleration. The
  nose comes up, and the collective comes down only slowly. Toy-plant territory, but it is the
  other half of "height sag" worth watching on the re-fly.
- **Behaviour-affecting constant outside body-layer:** `routine_power_soft_collective` is a
  `flight_profile.lua` field like its neighbours. It would want the tuning mechanism if
  aircraft-layer ever grows one.
- **Prose corrected, values kept:** three test docstrings called 2.0 "body-layer's shipped"
  `max_accel_mps2`. They now say "until U47". Those tests still fly at 2.0, a value the pilot can
  still tune to. Two present-tense profile comments that quoted 1.9 were updated. The dated
  historical "against a 1.9 cap" measurements were left alone.
- **Comments pruned: none.** Added: the 3b precedence reason, and the
  `collective_ff_rate_max_per_s` coupling. `implementation-s14-fixes.md` was corrected in place,
  with "superseded"/"corrected" markers rather than deletions.
