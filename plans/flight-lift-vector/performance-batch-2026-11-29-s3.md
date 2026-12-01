### Performance Review

This batch (BL-16 lift-vector law, video game add-on: Petrobrain for DCS World, Mi-24P
flight-control law reviewed here is a simulated game system). Diff range `32cb4eb6..9040ddc8`
(sortie-3 batch, 2026-11-29/30): the climb-scoped pedal limit re-scoping (`state.climb_commanded`
gate + graded `climb_pedal_scale`), the second (any-height) speed-up trigger, the two-tier VRS
descent taper, the per-axis anti-windup split (`phi_not_following`/`theta_not_following` replacing
one combined gate), new state fields (`climb_commanded`) and tuning constants
(`pedal_climb_margin_band_frac`, `pedal_truly_pinned_margin_frac`, `vrs_tight_ias_kmh`,
`vrs_tight_max_descent_mps`), plus body-layer's SAU sequence `wait_s(0.5)` press/release rows and
the removal of the 60 s `SAU_TAKEOVER_RETRY_WINDOW_S` re-fire from `body.py`. No hard real-time
budget applies yet (Petrobrain Runtime has not started); the bars are the standing ones: no needless
per-frame allocation, no redundant query, work gated to the frequency it actually needs. Prior
verdict: `performance-batch-2026-11-29.md` (APPROVED — MONITOR), carried forward and directly
re-measured below, as that pass's own MONITOR item asked.

Diff confirmed scoped: every `flight_control.lua` hunk lands inside `law_apply_goal`,
`law_init_at_take`, `law_update` (climb-limit, VRS taper, anti-windup, speed-up-trigger blocks) or
`read_measured`'s IAS-validity check — `run_active_frame`/`run_flight_control`/`command_for`/
`write_outputs` are untouched by this diff (`git diff 32cb4eb6..9040ddc8 -- aircraft-layer/dcs-export/Petrobrain/flight_control.lua`
hunk headers all fall before line 3070 or are the single `read_measured` hunk at ~3070; those five
functions start at 3000/4221/4281/4568 — none has a hunk header inside it).

### Findings

#### `law_update`'s new climb-limit scoping, speed-up trigger, two-tier VRS taper, split anti-windup gates — scalar arithmetic, no new allocation

- **Location:** `law_update` (`flight_control.lua:~1657-1950`, `~2319-2370`).
- **Risk:** none credible. Verified directly against the `luac5.1 -p -l` listing for this tip:
  `law_update`'s own disassembly block (listing lines 1435-3017, confirmed by its final
  `RETURN [2569]` matching the source's own closing `end`) contains exactly **one** `NEWTABLE`
  (the pre-existing `next_state` `pairs`-copy at the top) and **zero** `CONCAT`/`CLOSURE`
  instructions. Every new term this batch adds — `a_ref_is_plain_shaper`, `climb_pedal_scale`,
  `vrs_cap`/`tight_frac`, `pedal_truly_pinned`/`altitude_cannot_be_held`/`recovery_mps`,
  `phi_not_following`/`theta_not_following` — is a boolean combination, one `math.max`/`math.min`/
  `law_clamp` call, or one multiply over existing locals/upvalues. None allocates. This confirms
  the diff reading (every added hunk is `if`/arithmetic over scalars) rather than relying on it.
- **Action:** none.

#### SAU sequence press/release rows (`wait_s(0.5)` × 4, each direction) — one-shot, event-driven, non-blocking

- **Location:** `controls-to-petrovich.md`/`controls-to-player.md` (4 channel rows each, now
  press→`wait_s(0.5)`→release instead of a single press); `belief/effector_engine.py:~650`
  (`next_due_sim = now_sim + row.wait_s`).
- **Risk:** none. This sequence fires once per takeover/handback edge (a handover event, not a
  per-frame or per-poll recurring cost), and `wait_s` is implemented as a due-time check advanced
  on the normal poll loop (`next_due_sim`), not a blocking `time.sleep` — confirmed by reading the
  implementation, not inferred. The added latency (4 × 0.5 s = 2 s per direction) is sequencing
  behaviour (deliberately holding a momentary button down), not a throughput or CPU cost, and does
  not block the main thread.
- **Action:** none.

#### `SAU_TAKEOVER_RETRY_WINDOW_S` removal — strictly less per-poll work than the prior pass measured

- **Location:** `body.py` — removed field (`sau_takeover_retry_until_sim`), removed constant, and
  the `elif runner.sau_takeover_retry_until_sim is not None:` branch (mode check, window check,
  conditional re-fire) collapses to nothing.
- **Risk:** none; this is a net reduction. The prior pass had already found this branch's own cost
  immaterial (poll-rate, O(1) comparisons); removing it outright removes even that. No replacement
  mechanism was added in its place.
- **Action:** none.

#### New tuning constants / limits-dict fields (`pedal_climb_margin_band_frac`, `pedal_truly_pinned_margin_frac`, `vrs_tight_ias_kmh`, `vrs_tight_max_descent_mps`) — module-level scalars, unchanged call pattern

- **Location:** `flight_profile.lua` (two new profile fields), `belief/flight_control.py` (two new
  `tuning.real` constants plus two new keys in `flight_control_limits()`'s returned dict),
  `api/server.py` (two new bound-check entries in `_FLIGHT_CONTROL_LIMITS_BOUNDS`).
- **Risk:** none. Same shape as every existing limits field: a fixed-size dict built at lease-send
  rate (not per DCS frame), one more key-for-key bound lookup on an already-small static dict.
- **Action:** none.

#### Lua upvalue/local budget — re-measured directly on tip `9040ddc8`, as the prior pass's MONITOR asked

- **Location:** `luac5.1 -p -l` on `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` at
  this tip, each function's own header line:
  - `law_update`: **9/60** upvalues (unchanged from the 2026-11-29 pass), **153/200** named locals
    (up from 145 — the new `a_ref_is_plain_shaper`, `climb_pedal_scale`, `vrs_cap`, `tight_frac`,
    `pedal_truly_pinned`, `altitude_cannot_be_held`, `recovery_mps` (second trigger), and the split
    `phi_not_following`/`theta_not_following` replacing the one combined
    `attitude_not_following`), 76.5% of the 200-local ceiling, up from 72.5% last pass.
  - `run_active_frame`: **37/60** upvalues — **unchanged**, confirmed (this batch's diff touches no
    line inside this function's source range, 4281-4565).
  - `run_flight_control`: **38/60** upvalues — **unchanged** (4568-4786, untouched).
  - `command_for`: 8/60 upvalues; `write_outputs`: 7/60 — both unchanged (4221-4255, 3000-3030,
    both untouched).
  - Module-level (`main` chunk) locals: **132/200** — unchanged (no new module-level locals; every
    addition this batch is function-local to `law_update` or a `flight_profile.lua`
    table field, not a new top-level `local`).
- **Risk:** low but worth tracking. `law_update`'s own local count is the fastest-moving number
  across the last three passes (139 → 145 → 153), entirely from this stage's own debugging work
  (new scalar locals to name intermediate conditions), and is now at 76.5% of Lua 5.1's 200-local
  ceiling for that one function. `run_active_frame`/`run_flight_control` remain exactly where the
  last two passes left them (37/60, 38/60) since neither has been touched in three batches running.
  Hitting the 200-local ceiling is a hard compile-time error in Lua 5.1 (not a runtime failure), so
  the actual risk is "a future debug pass fails to compile," not a runtime performance cost — this
  is tracked here because it is the same measurement this role has been asked to carry forward,
  not because it is a hot-path throughput risk.
- **Action:** MONITOR. Re-measure `law_update`'s local count again at the next stage that adds
  scalar locals to it (three consecutive batches have), and flag to the Architect/Implementer if it
  crosses ~90% (180/200) — at that point splitting part of `law_update` into a called-with-locals
  helper function (as `law_outputs`/`law_terrain_w_floor` already are) becomes the cheap fix, before
  it becomes a forced one. `run_active_frame`/`run_flight_control` need no re-measure until a batch
  actually touches them (still true this pass).

### Verdict
APPROVED — MONITOR

Every change in this batch — the climb-limit re-scoping and its graded taper, the second speed-up
trigger, the two-tier VRS descent cap, the per-axis anti-windup split, the new tuning constants, the
SAU sequence's explicit press/release rows, and the `SAU_TAKEOVER_RETRY_WINDOW_S` removal — is
scalar arithmetic over existing locals, a one-shot event-driven sequence change with no blocking
wait, or a straightforward net reduction in per-poll work. No new per-frame allocation (`law_update`'s
own `NEWTABLE` count stays at one, the pre-existing `next_state` copy; zero `CONCAT`/`CLOSURE`
added), no new redundant query, no new blocking work on any hot path. The Lua local-count MONITOR
carries forward, sharpened: `law_update` is now at 153/200 locals (76.5%, up from 139→145→153 across
three consecutive batches touching only this function), while `run_active_frame` (37/60) and
`run_flight_control` (38/60) remain untouched for the third batch running and need no re-measure
until one actually touches them. Nothing here blocks Reviewer/Security/DoD.
