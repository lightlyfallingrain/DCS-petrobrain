# BL-B123 — Pilot and copilot seats: security deep analysis

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the seats, the 9K113 and attack runs named below are simulated Mi-24P cockpit systems, not
real hardware.

**Batch:** Stages 1-6 of `plans/bl-b123-seats/plan.md`, `feature/bl-b123-seats`, commit range
`8add838b..dff662528507946ca32442ecfecd7cfed6b5f3d4` (one security pass for the whole batch, per
root `CLAUDE.md` "Agents" cadence).

### Dependency Status

No dependency change. No new import outside the standard library and this subproject's own
modules (`perception.cockpit_mask`, `belief.effector_engine`, etc.) — confirmed by reading the
diff's import blocks (`body-layer/src/body.py`, `belief/crew_console.py`).

### Threat-model framing

Per standing project direction (memory `feedback_lan_commands_not_a_threat`, 2026-11-28): a LAN
peer sending Petrobrain a valid-looking command or value is a non-issue here. This feature's only
new externally-sourced datum is the camera seat (`apw_seat` → `ParkedFlightState.player_seat`),
and it is not new to this branch — it already existed and was already security-reviewed on
`feature/seat-change-triggers` (memory `project_seat_change_triggers_deep_analysis`). What is new
on *this* branch is purely internal consumption: `CrewState.seat` is derived from the
already-validated `player_seat` field and threaded through perception/effector/speech code that
has no further external input of its own.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer/src/belief/ai_pilot_wheel.py:441-446` (`_as_seat`) | Allow-list validation of camera seat string | **Not touched by this branch; re-verified unchanged.** Still `value == "pilot"` / `value == "operator"` else `None` — a closed string-equality allow-list, no numeric conversion path. Confirms the positive pattern from `project_seat_change_triggers_deep_analysis` still holds: `apw_seat` never reaches `int()`/`float()`, so the recurring NaN/Infinity/int-conversion LAN-boundary bug class does not apply. | None — false positive / confirmed clean, not a new finding. |
| Every new keyword this branch adds (`run_once(seat=...)`, `check_visibility(station=...)`, `advance`/`_sequence_for(role=...)`, `decide`/`query`/`_current_alignment`/`_no_look_cause`/`_callout_may_speak`(`station=...`)) | Internal `Literal`/`str` parameter threading, not a new trust boundary | All values originate from `CrewConsole.current_crew_state().seat`, itself derived from the already-allow-listed `player_seat` (`"pilot"`/`"operator"`/`None` → `"copilot"`/`"pilot"`, a closed two-way mapping with no `else`-fallthrough to an unvalidated string). No new string ever reaches `COCKPIT_MASKS[station]`, `sequences.get((AIRCRAFT, role, trigger.value))`, or any dict/mapping lookup from outside this closed set — a `KeyError`/wrong-role no-op, not an injection or a crash on malformed input, confirmed by reading `_sequence_for`'s own doc ("a `role` with no matching sequence file is a true no-op"). | None. |
| `body-layer/src/belief/crew_console.py` seat gates (`_handle_observ_on/_off`, `_handle_point`, `_handle_launch`, `_handle_engage`'s missiles branch) | New early-return gates before mutation | Mutation-sensitive: each gate runs before any state write (confirmed by Reviewer's own point 3, re-checked here by reading the diff) — a rejected call touches no effector, no `aircraft_client` write, no task registration. No new attacker-controlled path into `aircraft_client`; the only way to reach these handlers is the already-accepted voice/confirm-band command surface, which is explicitly out of scope per the standing LAN-commands-not-a-threat rule. | None. |
| `perception/cockpit_mask.py` — new `_PILOT_MASK` module-level constant | Hardcoded calibration data | Not a secret, not user/attacker input — a geometry placeholder explicitly marked "not measured." No security relevance; this is the placeholder-accuracy risk Reviewer and the plan's own Risks section already carry (correctness/calibration, not security). | None (not a security finding — noted only to record it was looked at and dismissed). |
| Full-repo `/security-grep` sweep (type:ignore/noqa, error suppression, credentials, eval/exec, subprocess, network APIs, unbounded reads, file writes, `raise`/`assert`) | Steady-state hits only | No hit falls inside a line this branch's diff touches. All hits (`crew_console.py:7964`'s pre-existing `except Exception: # noqa`, `body.py`'s pre-existing `shutil.get_terminal_size()`/log-file `open(..., "a")` calls, etc.) are pre-existing lines at different offsets than anything in this diff — confirmed by cross-referencing grep hit line numbers against the diff's own hunks. Not this feature's finding. | None. |

No new listening socket, no new HTTP endpoint, no new file write path, no new subprocess/shell
call, no new `eval`/`exec`/`loadstring`/deserialisation, no new credential or LAN address in a
tracked file (confirmed: the diff touches no config/env file). This is an in-process,
same-machine belief/perception/effector change with exactly one externally-sourced input
(`apw_seat`), already validated before this branch existed and unchanged by it.

### Verdict

APPROVED

### Required Fixes

None.

### Closing check (every finding gets an ID or an explicit refusal)

No finding in this pass rose above "confirmed clean" / "not this feature's finding" — there is
nothing here that needs a backlog ID. The one correctness-adjacent item worth a line for the
record (placeholder rear-seat mask, not measured) is already tracked by `plan.md`'s own Risks
section and by Reviewer's "Optional Refinements" (E9/ASP-17V traceability gap, also already
flagged there) — not filed again here, intentionally, since both already have a documented home
and neither is a security finding.

### Passed to Reviewer

None beyond what Reviewer and Plan Aligner already carry on file (the placeholder rear-seat mask
accuracy risk, and the un-ID'd ASP-17V deferral) — nothing new surfaced during this security pass
that belongs to player-experience correctness rather than security.
