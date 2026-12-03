### Performance Review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game (Mi-24P/Petrovich); nothing reviewed here touches real hardware.

Batch: BL-B150 "simple break" (the plan's withdrawn 6-stage design replaced by a 3-stage removal:
Stage 1 already reviewed separately, `performance-bl-b150-s1.md`; this batch is the simple-break
removal, all three of its own commits) · `a3f96922..0d033b3e` ·
`aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, `flight_profile.lua`,
`aircraft-layer/src/api/server.py`, `body-layer/src/belief/flight_control.py`,
`body-layer/config/defaults.toml`.

Hot path: `law_update`, gated to `law_hz` ≈ 28-30 Hz inside DCS's Export environment (`run_
flight_control` itself runs every DCS frame, ~140 Hz, but the law step is explicitly not the same
cadence). "No hard real-time budget in this phase" (root `CLAUDE.md`); that constraint starts once
Petrobrain Runtime work begins. This diff is a **removal** — the prior pass (`performance-bl-b150-
s1.md`) flagged the Lua 5.1 200-local compile ceiling as the one real risk and asked for a
re-measure here; that is this review's main job.

### Findings

#### Lua 5.1 200-local ceiling — fell, as the plan expected; both headline numbers re-measured independently

- **Location:** `law_update` (`flight_control.lua:2841-3796`); the file's main chunk (module-level
  locals).
- **Check (measured myself, `luac5.1 -p -l -l` bytecode disassembly on the merged tip, not taken on
  the implementer's or reviewer's word — the review explicitly flagged this as not independently
  re-counted):**
  - `law_update`: header line reads `5 params, 126 slots, 27 upvalues, 142 locals, 188 constants, 0
    functions` → **5 + 142 = 147/200 (73.5%)**, down from the Stage 1 baseline's 162/200 — a
    **−15** drop, matching the implementation note's and `BL-B151.md`'s own claimed figure exactly.
  - Main chunk: `0+ params, 176 slots, 0 upvalues, 175 locals, 165 constants, 102 functions` →
    **175/200 (87.5%)**, up **+2** from Stage 1's 173 — the two new pure helpers (`law_h_ref_agl`,
    `law_break_goal`), also matching the claimed figure exactly.
  - `luac5.1 -p` on both changed Lua files compiles clean (re-ran it myself).
- **Risk:** not a runtime cost (compile-time local-slot ceiling, not a per-frame cost) but a real
  correctness-availability risk if crossed — past 200 the file fails to compile and mode 1 stops
  loading in DCS entirely (`[[BL-B147]]`'s own history). This removal moves `law_update` *away*
  from the ceiling (162→147, 15 locals of new headroom) rather than toward it, which is what the
  Stage 1 pass's re-check point was asking for. The main chunk's own number (175/200, 15 locals
  before `[[BL-B151]]`'s stated ~190 trigger) grew by 2, consistent with the net +2 functions
  (`law_h_ref_agl`/`law_break_goal`) and still not close to that trigger.
  `body-layer/ROADMAP/BL-B151.md` already carries these same two numbers, entered the same day —
  cross-checked against my own independent count rather than trusted on its own.
- **Action:** none. MONITOR lifted for `law_update` specifically — the pressure that justified it
  after Stage 1 is gone, because the six-stage plan that was going to keep adding to it was
  withdrawn and replaced by this removal. The main chunk stays the open item `[[BL-B151]]` already
  tracks (175/200, no new trigger reached).

#### `law_break_goal` and its write-back — confirmed once per break command, not once per frame

- **Location:** `law_break_goal` (new, `flight_control.lua:1101-1123`), called from
  `apply_desired_changes_to_law` (`:5217-5281`), itself called once per frame from `run_active_
  frame` (`:5854`).
- **Check:** `apply_desired_changes_to_law` compares each of three stamps (`stamp_hdg`/`stamp_alt`/
  `stamp_spd`) against what was last applied and sets `changed` only when one of them differs from
  the previous frame's value, immediately overwriting the "last applied" copy with the current one
  in the same branch — so on every subsequent frame carrying the *same* command, all three
  comparisons are equal and `changed` stays `false`, hitting the early `if not changed then return
  end` before `law_break_goal` is ever reached. `goal.turn_rate_deg_s` (the signal `law_break_goal`
  gates on) is populated only inside the `stamp_hdg` branch, which only runs on that same
  edge-triggered frame. Read the full function body and the call site to confirm this directly,
  rather than taking the plan's "once per break, not per frame" framing on faith — it holds: a
  break command's height/speed goal and its write-back to `flight_desired` (`write_internal`, a
  new table literal + the `flight_desired.get()` round-trip that reads the stamp back) execute
  exactly once, on the frame the break's turn-rate goal is accepted, never once per `law_update`
  step at 28-30 Hz.
- **Allocation check:** grepped the whole diff for added table constructors in
  `flight_control.lua` (`git diff ... | grep -E '^\+' | grep -E '\{|table\.'`) — exactly two:
  `local out = {}` inside `law_break_goal` itself, and the `flight_desired.write_internal({...})`
  call's literal. Both sit inside the edge-triggered branch just described, not in the steady-state
  28-30 Hz path. No table allocation was added to `law_update`'s own per-step body.
- **Risk:** none credible.
- **Action:** none.

#### Net effect on `law_update`'s per-step branch count — lighter, as the plan intended

- **Check:** the diff removes, rather than adds, branches evaluated every `law_update` step:
  every `is_break`/`break_release`/`break_floor`/`s_turn`/`s_h`/`one_way` conditional in the
  altitude shaper, the governor, the HOLD-exit clause, the vff gate, the yaw-holding-heading clause
  and the speed-integral-freeze clause (full list in `plan.md` section 3, confirmed removed by grep
  in the review and independently spot-checked here) is gone outright rather than replaced by an
  equivalent amount of new logic — what replaces it is three ordinary ever-present goal fields
  (height/speed/the existing bank-rate override) flowing through machinery that already runs for
  every other command. `law_altitude_shaper`'s own local count fell too (86→79, per `BL-
  B151.md`, consistent with its branch count also shrinking), confirming the reduction isn't
  confined to `law_update`'s frame alone.
- **Trace cost:** five `dbg_*` fields (`dbg_break_hold_w`, `dbg_u_c_hold`, `dbg_s_turn`, `dbg_s_h`,
  `dbg_one_way`) and their `tostring()` calls are removed from `format_trace_line`, which only ever
  runs behind `if ran and FLIGHT_TRACE_ENABLED then` (confirmed still the only call site,
  `flight_control.lua:6347`) — zero cost either way in normal flight (tracing off), a small net
  reduction when tracing is on.
- **Risk:** none — this is the removal doing exactly what it set out to do.
- **Action:** none.

#### body-layer side (`flight_control.py`, `defaults.toml`, `server.py`) — one-time/config-path only, not hot-path

- **Check:** the only change here is removing one `tuning.real()`-declared constant
  (`BREAK_MAX_HEIGHT_LOSS_M`) and its key from `flight_control_limits()`'s returned dict, plus the
  matching `defaults.toml` entry and one bound removed from `server.py`. `flight_control_limits()`
  builds a dict of ~15 floats; this diff makes it one key smaller. This function is not called at
  `law_update`'s 28-30 Hz cadence — it feeds the `flight_lease` poll, body-layer's own slower
  cadence, already reviewed in prior passes and not touched here beyond the one removed key.
- **Risk:** none.
- **Action:** none.

### Verdict
APPROVED

No required changes. The one real risk the Stage 1 pass asked to re-check — the Lua 5.1 200-local
ceiling on `law_update` — fell from 162/200 to 147/200 (−15), independently re-measured with
`luac5.1 -p -l -l` on the merged tip rather than taken from the implementation note or the review
(which both left this unverified). The main chunk rose +2 to 175/200, matching the claimed figure
exactly and still 15 locals short of `[[BL-B151]]`'s own 190 trigger. `law_break_goal` and its
write-back are confirmed, by reading the gating logic directly, to run once per break command (an
edge-triggered stamp comparison), not once per frame or once per `law_update` step; the two new
table literals it introduces both sit inside that edge-triggered path. The removal reduces
`law_update`'s own per-step branch count rather than adding to it, consistent with the plan's
stated goal that the law "should be lighter after this removal."
