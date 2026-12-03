## Security Deep Analysis: BL-B150 Stage 1 (fast breaks — "the lever is countered, in all flight")

Petrobrain is a hobby add-on for the DCS World video game, single-player; the Mi-24P flight law
reviewed here is a simulated game system, not real hardware.

**Batch:** BL-B150 Stage 1, one stage, run on `fix/bl-b150-fast-break`. Commit range
`1f63dbab046970e1b826c70f470567306a832ad8..c98346651001f27499a5acc2938a7cd060648e0d`.

### Scope note

Per standing user direction, this review does not treat "a LAN peer can send Petrobrain a
well-formed command" as a finding, and the "whole project" threat model here is (1) malicious
code in a dependency and (2) an infected LAN machine probing network surfaces. This stage touches
neither: it is a pure in-process change to `Export.lua`'s `Petrobrain/flight_control.lua` and
`flight_profile.lua` (flight-law arithmetic and tuning constants) plus the three aircraft-layer
test files. No new dependency, no new HTTP endpoint, no new socket, no new file I/O beyond the
existing flag-gated local trace log.

### Dependency Status

No dependency change. No `pyproject.toml`/`requirements` touched; the diff is Lua-only plus
Python test files using only the project's existing test fixtures.

### What a LAN port scanner reaches

Nothing new. This stage adds no listener, no endpoint, no wire field. `aircraft-layer/CLAUDE.md`'s
documented LAN surface (telemetry poll, `flight_lease`/`flight` commands, `terrain_points`,
`cockpit_switch`, audio play/stop, `watched_args`/`read_args`) is unchanged by this diff — grepped
the diff for `http.`, `socket.`, `urllib` and none appear.

### Arbitrary code execution / access to the computer

None found. Grepped the full diff for `os.execute`, `io.open`/`io.popen`, `loadstring`/`dostring`,
`eval(`, `subprocess`, `pickle`, `yaml.load`, `exec(` — zero hits. The only persistence touched is
the pre-existing, flag-gated (`FLIGHT_TRACE_ENABLED`) local flight-trace log
(`flight_trace_log`/`format_trace_line`), which this stage only appends seven more numeric fields
to (`stick_lead`, `stick_trim_pending`, `u_c_lag`, `k_stick_stay`, `k_stick_fade`, `u_c_lag_s`,
`u_c_rate_want`), all written via `tostring()` on Lua numbers/booleans — no new path construction,
no data from an external source reaching a filename.

### Prompt injection / LLM surfaces

None — this stage is flight-control arithmetic; no text the model reads (transcripts, briefing
text, contact names) is touched.

### Input reaching the new law state — non-finite/out-of-range handling

Checked every new entry point for a non-finite or out-of-range value, from the wire (none), the
profile table (local Lua data, not externally supplied, but still checked as "sane values,
always" asks), and the sim (`measured`/`ias_kmh` reads):

- `law_stick_counter(ias_kmh, profile)` — a non-finite `ias_kmh` sets `found = true` immediately,
  short-circuiting interpolation so the function returns the first (lowest-speed) knot's values
  rather than a NaN-poisoned interpolation; a non-finite knot inside the table (`kmh[i]`) makes it
  return `0.0, 0.0, 0.0, 0.0` outright (the "missing" path, never a plausible default).
  `knot_stay`/`knot_fade` are built through `law_profile_num(..., 0.0)`, which itself resolves any
  non-finite profile entry to 0.0 via `law_is_finite`. Confirmed by direct reading (lines ~884-910).
- `law_raise_lag_s(ias_kmh, profile)` — non-finite `ias_kmh` returns `0.0` (lag off) before any
  arithmetic; every profile read goes through `law_profile_num`.
- `law_lever_follow(u_c, lag, rate, dt, lag_s, no_raise)` — non-finite `rate` takes the
  pre-existing `law_clamp(u_c + rate * dt, -1.0, 1.0)` path, identical in kind to the line this
  stage replaces (see AC-B24 discussion below), returning `0.0` for the new owed-travel output
  rather than propagating anything non-finite into `lag`.
- The new lower-bound branch (`collective_lower_bound_kmh`) is gated by `law_is_finite(ias_kmh)` —
  a non-finite speed disables the bound rather than applying a nonsensical one.
- `u_c_want = state.u_c + (state.u_c_lag or 0.0)`, now read by the break hold, calibration rate
  target, floor comparisons and the anti-windup saturation check, in place of bare `state.u_c`.
  Traced every site (matches Reviewer's Question 2): none of these reads introduces a new
  unguarded arithmetic path — they are the same comparisons/subtractions the prior code already
  performed against `state.u_c`, just offset by `u_c_lag`, which inherits non-finiteness only from
  an already-poisoned `state.u_c` or `rate` (see below).

**New states are bounded.** `next_state.stick_lead` is run through `law_clamp(stick_lead,
-LEVER_TRAVEL * max_fade, 0.0)` every step — `max_fade` is derived from the profile table via the
same `law_profile_num`-guarded loop, so this clamp's own bounds cannot themselves become NaN from
a bad profile entry (though `law_clamp` does not reject a NaN *value* — see AC-B24 below).
`trim_pending` is run through `math.min(..., LEVER_TRAVEL * max_stay)`, same posture. Both match
"sane values, always": the new states stay within the physical lever/stick-travel envelope under
normal (finite) operation.

### AC-B24 (pre-existing, filed) — does Stage 1 widen it?

**No.** AC-B24 (`aircraft-layer/ROADMAP/AC-B24.md`) is `law_clamp(v, lo, hi)` returning a NaN `v`
unclamped rather than `lo`/`hi`, because both its comparisons are false for NaN under IEEE754.
Confirmed still present and unchanged (`law_clamp`, flight_control.lua:612-616) and confirmed to be
the exact mechanism `law_lever_follow`'s non-finite-rate branch and the ordinary branch's
`law_clamp(u_c + lag + rate * dt, -1.0, 1.0)` both rely on for their *finite*-input clamping. The
Reviewer's own Question 4 already traced this in detail and reached the same conclusion I reach
independently by reading the diff: Stage 1 adds new *readers* of `state.u_c`/`u_c_want` (the break
hold, calibration, the floor check, anti-windup, now `u_c_i`), but every one of them previously
read bare `state.u_c` and would have been identically poisoned by an already-NaN `state.u_c` — the
blast radius is unchanged, not enlarged. `u_c_lag` cannot become non-finite except by inheriting
it from an already-non-finite `u_c`/`rate`, so no new independent entry point for a NaN exists.
This matches the implementation notes' own "Notable" disclosure ("A non-finite lever rate still
reaches `u_c` itself, as before this stage; only the stick, the three states and the pedals are
guarded. Pre-existing, not changed.") and the review's Question 4. **Not re-reporting AC-B24
itself** per the task's instruction; recording here only that Stage 1 does not widen it, and that
Review already asked for it to be tracked, which it now is (filed as AC-B24, 2026-12-03, same day
as this stage).

### Secrets

None found. No credentials, tokens, keys, or API secrets appear anywhere in the diff (tuning
constants and profile numbers only).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `flight_control.lua:612-616` (`law_clamp`) | NaN comparison pass-through | Pre-existing (AC-B24), not widened by this stage — new readers of `state.u_c`/`u_c_want` inherit the same pre-existing poisoning path, none independently | None — already tracked as AC-B24 |
| `flight_control.lua:875-949` (`law_stick_counter`, `law_raise_lag_s`, `law_lever_follow`) | New pure helpers consuming `ias_kmh`/profile/`rate` | Each resolves a non-finite input to 0/the "missing" path before any arithmetic that would propagate it further; matches project's standing "finite-at-the-boundary" convention | None |
| `flight_control.lua:3514-3523` (new `collective_lower_bound_kmh` branch) | Speed-gated rate bound | `law_is_finite(ias_kmh)` guard present; non-finite speed disables the bound rather than misapplying it | None |
| trace line additions (`format_trace_line`) | 7 new numeric fields appended | Written only to the pre-existing flag-gated local debug log via `tostring()`; no wire exposure, no path construction from external data | None |

### Verdict

**APPROVED.**

### Required Fixes (if any)

None.

### Not filed (intentionally)

- AC-B24 itself was already filed by the Reviewer/implementer process on 2026-12-03 (same date as
  this stage), per the task's instruction not to re-report it. This review only adds the
  confirmation that Stage 1 does not widen it — no new backlog item needed for that confirmation.
- No other finding in this report rose to a level requiring a tracked backlog item: everything
  checked above resolved to "guarded" or "no new surface," not to an open risk needing a decision.

### Passed to Reviewer

(Findings whose consequence is player-experienced correctness, not security — no verdict given,
per scope.)

- None beyond what Reviewer's own report (`review-bl-b150-s1.md`) already covers in full (the
  lever-position delay on reversal, the plan-table documentation nit, Card A coverage). I have
  nothing additional to add in this category.
