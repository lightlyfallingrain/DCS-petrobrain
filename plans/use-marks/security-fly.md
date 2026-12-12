## Security Deep Analysis: fly-to-mark (`feature/bl20-fly-to-mark`)

Batch: Stage 6 port (single stage, built and reviewed as one batch), commit range
`cad9a3329cf04be2e1ab008a70a268cbe2452dff..b7241082fa245fe832fa04ec5f5e2164c1b0db83`.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "fly to mark" steers the simulated co-pilot's game aircraft toward a numbered map point,
nothing here controls real hardware.

### Dependency Status

No dependency change. No new package, no new install-time script.

### Scope and what was checked

- The new `mark.fly_to` Lua action (`config/rules/marks.lua`) and its parameter bounds
  (`rules/actions.py`'s `ActionParam(name="index", lo=1, hi=9999)`).
- `belief/mark_flight.py`'s pure `decide_mark_flight` — heading/range arithmetic, NaN/Inf/bounded
  output ("sane values, always").
- `crew_console.py`'s `fly_to_mark`/`_drive_mark_flight_heading`/`drain_mark_flight` and the ten
  Co-moving Fields clear sites.
- `body.py`'s `fly_to` closure in `_mark_ops_fn` and the forced-handover clear.
- Whether this port opened any new wire/LAN surface. It did not: `mark.fly_to` dispatches through
  the existing Lua rule engine / `MarkActionOps` machinery that every other `mark.*` action already
  uses; no new listener, socket, or HTTP route.

Scoping used throughout: single-user, LAN-only; a LAN peer sending Petrobrain a well-formed command
is not itself a threat (standing project rule) — only OWASP-style flaws (injection, unbounded/
malformed input, crashes, resource exhaustion, secrets) count.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `src/rules/engine.py` (`_make_action_wrapper`, `digits()`) | NaN/Infinity-before-`int()` at the Lua→Python action boundary — the project's recurring finding class | Already guarded: both the generic argument validator (line ~254) and `digits()` (line ~426) check `math.isfinite` before `int()` and raise `RuleRuntimeError`, which `run_rule` catches and turns into the "Action file error" readback. `mark.fly_to`'s `index` param and the `marks.lua` rule's two `digits(...)` calls (`s.index`, `r.heading_deg`) inherit this unchanged — not a regression, nothing new introduced by this port. | None |
| `src/belief/mark_flight.py:69-104` (`decide_mark_flight`) | Heading/range arithmetic on `ownship`/`goal.world_center` | `bearing_deg`/`range_m`/`angular_delta_deg` (`perception/geometry.py`) are closed-form (`atan2`, `sqrt`, `%360.0`) over finite inputs — cannot themselves produce NaN/Inf given finite operands, and the result is explicitly wrapped into `[0, 360)`. `ownship` is an already-validated `OwnshipState` (not a new wire boundary — this function never touches raw DCS/LAN bytes), and `goal.world_center` comes from `_origin_position`, the pre-existing, unchanged mark-position resolver. `heading_deg` returned up through `fly_to_mark`/the Lua rule is `round(heading_deg) % 360`, an int always in `[0, 360)` — satisfies "sane values, always" for a value reaching a flight-control setter. | None |
| `src/belief/crew_console.py` (`_drive_mark_flight_heading`) | Internal non-speaking heading setter, re-issue rate | Re-issue is gated by `MARK_FLIGHT_HEADING_DEADBAND_DEG` (deadband, not every poll) — bounded re-issue rate as required; not an unconditional per-poll write that could spam the flight-control transition field or wedge a poll loop. | None |
| `src/belief/crew_console.py` (ten Co-moving Fields clear sites) | New field (`mark_flight_goal`) written/cleared from many call sites | Pure state-machine correctness (this is Reviewer's territory and was reviewed); no injection, no external input reaches these sites directly — they are triggered by already-validated voice-rule dispatch. No security concern. | None |
| `src/rules/actions.py` (`MARK_ACTIONS` / `fly_to` `Action` entry) | New action surface reachable from a Lua rule | Bounded int param (`lo=1, hi=9999`), routed through the existing generic validator above; `_mark_fly_to`/`MarkActionOps.fly_to` are thin typed wrappers with no shell/file/eval/deserialization involved. | None |
| `config/rules/marks.lua` (`fly_to_mark` rule) | New Lua-callable surface | Same shape as every other shipped rule in this file (`mark.exists` pre-check, `say(...)` with `digits(...)`); no new Lua globals, no `dostring`/`loadstring`, nothing that turns received text into code beyond the sandboxed rule engine every other rule already uses. | None |

### Secrets / public-repo check

`git diff cad9a3329cf04be2e1ab008a70a268cbe2452dff..b7241082fa245fe832fa04ec5f5e2164c1b0db83`
grepped for key/secret/token/password and private-range IP literals (`192.168.`, `172.16-31.`,
`10.x.x.x`) across the whole batch — no hits. No credentials or personal data committed.

### Verdict

APPROVED

### Required Fixes (if any)

None.

### Passed to Reviewer

(none — this port's correctness properties, the Co-moving Fields table and the deadband/CPA
behaviour, were already covered by Reviewer on the original Stage 6 build this ports verbatim, per
`implementation-fly.md`'s own account; nothing new surfaced here that belongs to that role instead
of this one.)
