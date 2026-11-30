## Security Deep Analysis: flight-lift-vector batch (1a66cf9c..39e09306)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation **video game** (Mi-24P,
AI copilot "Petrovich"). Nothing in this batch controls real hardware. Threat model per user
direction: single-user, LAN-only; the only realistic attackers are (1) malicious code in a
dependency and (2) an infected LAN peer scanning ports / sending packets. A LAN peer sending
Petrobrain commands is explicitly *not* a threat per prior user direction.

### Scope

Commits reviewed: `b9d27c14` (pedal-ceiling domain fix, `flight_control.lua`), `e26cd717`
(`climb_commanded` direction fix), `886efa6a` (body-layer `effector_engine.py`: blind_write rows
skip readback), `236a31a7` (`w_ref` braking-distance ceiling), `39e09306` (two new trace fields).
Supporting test/doc commits in the same range read for context only.

### Dependency Status

No dependency change. Nothing added to any `pyproject.toml`, `package.json`, or Lua `require` set
in this range — all five code commits touch only existing modules (`flight_control.lua`,
`effector_engine.py`) and their own test files.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` (`w_ref` ceiling, `~1750`) | `math.sqrt(2.0 * math.max(alt_accel_cap, 1e-6) * math.abs(err_h))` | Sane-values check: the `math.max(…, 1e-6)` floor and `math.abs(err_h)` guarantee the radicand is always `>= 0`, so `sqrt` can never return NaN here regardless of sign/magnitude of `err_h` or a misconfigured `alt_accel_cap`. `err_h` itself is a difference of two values this module already treats as finite elsewhere (not newly introduced). No exploitable path — this is purely internal game-state arithmetic (DCS Export API), not reachable from the LAN. | None. False positive / non-issue, documented. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` (`law_apply_goal`, `climb_commanded`) | `goal.alt_m > state.h_ref` replaces an unconditional `true` | Internal comparison on in-process game state (not externally supplied over the network — goal values originate from the mission/behaviour layer already treated as trusted per the LAN-is-not-a-threat direction). A non-finite `goal.alt_m` would simply make the comparison `false`, which only affects a protective-flag heuristic (`h_ref` re-snap gating) — no crash, no code execution, no sane-value violation (the flag itself never reaches an actuator directly). | None. |
| `aircraft-layer/dcs-export/Petrobrain/flight_control.lua` (pedal-ceiling domain, multiple sites) | Removed a `write_bias_pedals` term that was being double-applied; now compares `state.pedal_total` directly against `fc_pedal_ceiling` | Pure arithmetic/domain correction (both operands law-domain). No new unguarded division — the one division (`pedal_margin_frac`) already guards `pedal_ceiling_for_last > 0.0` before dividing, unchanged by this diff. No NaN/inf path introduced. | None. |
| `body-layer/src/belief/effector_engine.py:613-650,775-783` | `needs_snapshot` gate skips `client.read_args(...)` for a `SwitchRow` that is `blind_write` **and** has no `condition` | This looked, on first read, like exactly the "momentary button held" and "conditioned row skips its readback" risks named in the task brief — checked directly against the diff and the new tests (`test_blind_write_never_waits_on_a_failing_readback`, `test_blind_write_press_then_release_survives_a_frozen_sim_clock`). Both risks are the *opposite* of what the code does: (1) `needs_snapshot` is forced `True` whenever `row.condition is not None`, so a conditioned row is **never** exempted from its readback — only unconditioned `blind_write` rows are; (2) the scenario that used to leave a button stuck was the **old** code (give-up clock measured in sim time, which stalls exactly when telemetry — and thus the clock — stalls, so the release row's read never resolved and the release was never attempted). The new code removes the dependency on that read entirely for rows that never use it, so the release fires unconditionally and promptly — the new test proves press-then-release lands with zero reads. This is a correctness/availability fix, not a new write-without-verification exposure: `blind_write`'s self-check bypass at write time (`_execute_switch_row`, unchanged by this diff) already existed and was already judged safe for momentary-button shapes before this batch. | None — false alarm on first read, resolved against code and tests. |
| `body-layer/src/belief/effector_engine.py:778` (ad hoc write path) | Same `blind_write` skip mirrored for `ad_hoc_effector_def` | Same reasoning as above; symmetrical fix, no asymmetry between the trigger-run and ad-hoc paths. | None. |
| Full diff | grep for `eval(`, `exec(`, `loadstring`, `dostring`, `os.execute`, `subprocess.`, `pickle.load`, `yaml.load(`, hardcoded secret/token/key patterns | Zero hits in the added/changed lines. | None. |
| `aircraft-layer/tests/test_flight_control_law.py` | New tests reuse the pre-existing `_run()` harness (`subprocess.run` over a locally-authored Lua driver string) | Pre-existing test infrastructure, not touched by this diff's logic; driver strings are test-authored, not external/untrusted input. | None. |

### LAN / port-scanner surface

No new listening socket, no new HTTP endpoint, no new parsing of bytes received over the network in
this batch. The effector-engine change affects in-process polling against the (trusted, per prior
user direction) aircraft-layer client; it does not change what an external LAN peer can reach or
send.

### LLM prompt injection

No new text surface read by a model in this batch (no speech transcript, mission text, or tool
result parsing touched). Not applicable.

### Passed to Reviewer

(None — this batch's correctness content, including the "sane values, always" aspects, was already
the subject of its own review pass, `plans/flight-lift-vector/review-2026-11-30-s7s8.md`, which this
analysis read for context and found consistent with the code.)

### Verdict

APPROVED

### Required Fixes (if any)

None.
