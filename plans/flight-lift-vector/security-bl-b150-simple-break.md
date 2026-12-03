## Security Deep Analysis: BL-B150 simple break

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its
controls and its flight law are simulated game systems; nothing here touches real hardware.

**Batch:** BL-B150 simple break (the sole stage in this batch) — `a3f96922..0d033b3e`. Reviewed at
branch `fix/bl-b150-fast-break` tip `0d033b3e`, fast-forwarded from `main` (`e12916cd`, a strict
ancestor, clean tree before the merge). Scope per dispatch: `git diff a3f96922..0d033b3e --
aircraft-layer body-layer`.

### What this is

A removal-heavy simplification of the break manoeuvre in `flight_control.lua`: ~11 break-only
branch sites, 4 state fields, 7 profile constants, 1 wire limit (`break_max_height_loss_m`) and
~25 tests are deleted; a break is now flown as three ordinary goals (heading, height-he-has-now,
200 km/h) through the unmodified ordinary law, with only bank cap (40°) and roll-in rate kept
break-specific. One new pure helper, `law_break_goal`, fills in the height/speed parts; one new
write-back path in `apply_desired_changes_to_law` pushes those parts to `flight_desired` the same
frame. No new dependency, no new network listener, no new HTTP endpoint, no new file I/O, no new
shell/exec/deserialization call anywhere in the diff (checked by grep across the full diff for
`socket|subprocess|os.system|eval(|loadstring|dostring|pickle|requests.|urllib|import`, no hits
outside an unrelated test's own `import` of its sibling test module).

### Dependency Status

No dependency change. Confirmed by reading the plan's own "Value against effort" accounting (~25
lines in, ~2300 out) and by grep — nothing added to either subproject's manifest.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, new `law_break_goal` (~line 1091) | New value entering the law from a goal command, at the exact boundary "sane values, always" cares about | `law_break_goal` guards every new write with `law_is_finite` (which correctly rejects NaN via `v ~= v` and both infinities, unchanged by this diff) before writing `out.alt_m`/`out.ias_kmh`; a non-finite `h_ref_agl`, `floor_m`, `state.alt_goal_m`, or `profile.break_speed_goal_kmh`/`state.speed_goal_mps` simply leaves that part out and the standing goal stands, never propagating NaN/inf downstream. Confirmed by reading the function directly and by the new test `test_a_non_finite_input_leaves_the_part_out` (both LuaJIT and PUC Lua, `0/0`/`1/0`/`-1/0`), independently re-verified by the Reviewer's own report. | None |
| same file, `apply_desired_changes_to_law`'s new write-back (~line 5255) | Writes computed `alt_m`/`alt_ref`/`ias_kmh` into `flight_desired` via `write_internal`, which itself does no finite-validation | `write_internal` is only ever called here with values that already passed `law_break_goal`'s finite guards above — not a new unguarded sink, and `flight_desired` is in-process Lua module state, not wire-reachable (no socket, no file, no exec touches it). | None |
| `break_max_height_loss_m` removed from `fc_limits`/`FC_LIMIT_BOUNDS` (Lua), `_FLIGHT_CONTROL_LIMITS_BOUNDS` (`aircraft-layer/src/api/server.py`), `BREAK_MAX_HEIGHT_LOSS_M`/`flight_control_limits()` (`body-layer/src/belief/flight_control.py`), and `defaults.toml` | Candidate "removed the last bound on a value that reaches a control" pattern | The field itself (the break-only state it bounded) is removed in the same diff, consistently, in all four places — grep-confirmed zero remaining references outside dated/superseded prose. This is bound removal that tracks mechanism removal, not a bound silently dropped off a value that still flows to a control. The replacement floor protection (`f_eff`, unconditional `math.max(alt_goal_agl, f_eff)`) now applies to a break exactly as it does to every other command — confirmed by the diff at `flight_control.lua` ~line 2014 and by the Reviewer's `test_terrain_protection_in_a_break_is_the_ordinary_one` (bit-for-bit vs. the override stripped). | None |
| `aircraft-layer/src/api/server.py`, `_FLIGHT_CONTROL_LIMITS_BOUNDS` parser (~line 2007-2029) | Wire-boundary limits parser, unchanged logic, one fewer key | Still rejects a non-finite/out-of-bounds/wrong-type value for every remaining key with a 400 and names the offending field; `isinstance(value, bool)` excluded before the numeric check (bool-as-int trap avoided). No regression from removing one key from this dict — a peer sending the old `break_max_height_loss_m` key is simply ignored (the loop only reads keys present in `_FLIGHT_CONTROL_LIMITS_BOUNDS`), not an injection point. | None |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, `law_clamp` (pre-existing, unchanged) | `law_clamp(v, lo, hi)`'s two comparisons are both false for NaN, so NaN passes through unchanged into `u_c` | Pre-existing gap, already filed as `AC-B24` (open, 2026-12-03, BL-B150 Stage 1 review). Confirmed not introduced or worsened by this diff: no new `u_c_rate` source was added (the only new write-back values, `alt_m`/`ias_kmh`, go through `law_break_goal`'s own finite guard, never through `law_clamp` into `u_c` directly), matching the Reviewer's own independent check of the same question. | None here — tracked separately as `AC-B24`, not re-filed |

### LAN/OWASP-style surface

No listening socket, HTTP endpoint, or parser changed shape in this diff. The one wire boundary
touched (`_FLIGHT_CONTROL_LIMITS_BOUNDS`) only lost a key it used to validate; its `Content-
Length`-bounded JSON body read, type/finite/range checks and whole-message-reject-on-bad-field
posture are all unchanged. No new unauthenticated endpoint does more than its stated job; no LAN
peer gains any new reach. Per the project's standing rule, a LAN peer sending a valid-looking break
command is not a threat and is not assessed as one here.

### LLM prompt injection

No model-facing text path touched by this diff (no speech transcript, mission/briefing text, or
tool-result parsing changed). Not applicable.

### Secrets

None introduced; none found.

### Verdict

APPROVED

### Required Fixes (if any)

None.

### Passed to Reviewer

(Already reviewed and approved — `plans/flight-lift-vector/review-bl-b150-simple-break.md` — noted
here only for completeness, not reopened.) The descending-break collective-raise-rate finding
(asked ~1.8/s, flown ~0.56-0.74/s, below the 1.1/s upset trigger) is a player-experience/flight-law
correctness question already surfaced by the Reviewer as an optional refinement (a missing card
row), not a security matter — no verdict given here.

### Note on AC-B24

Not a finding of this pass — already filed and open (`aircraft-layer/ROADMAP/AC-B24.md`,
2026-12-03). Confirmed here, independently, that this diff neither introduces nor worsens it: the
diff's only new values written toward a control (`alt_m`, `ias_kmh` via `law_break_goal`) are
finite-guarded before they ever reach `flight_desired`, and no new `u_c_rate` source was added.
Mentioned for completeness per this role's "every finding gets an ID or an explicit refusal" rule —
this one already has an ID and needs no new one.
