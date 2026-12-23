# BL-W19 — alignment

## Goal check

Goal Aligner (pre-design), assessed `98abf973`. Verdict: CONCERNS. The user settled them as U3–U6 (`explore-notes.md`).

- **E1** Rules read `param.mission_phase()` (`"departure"`/`"return"`/`nil`) and `param.waypoint_reached()` (last held-list index or `nil`) (U2, U6).
- **E2** Both triggers fire once per real change, including the first value. A restart or Send resets silently (U1, U4, U5).
- **E3** Values come only from his own position against mission knowledge. This holds.
- **E4** On a same-base mission the ramp reads "departure", never "return" (U3).
- **E5** Conventions follow `param.*` and `waypoint.get`.

F1, F2, F5 and F6 became U3–U6. F3, F4 and F7 went to the Architect. F8 (brain `get_situation`) is asked at close.

## Plan check

Goal Aligner (post-design), assessed `plan.md` at `20ef88fd`. **Verdict: CONCERNS.** Aligned except P1.

| Check | Result |
|---|---|
| U1, U2, U5 | Met |
| U3, held list | Met. The gate is its own WP0, re-armed by the route load and by each Send |
| U3, mission-file phase | **P1** |
| U4 | Met. Fires on `new is not None and new != prev`. Restart and Send pass through `nil` |
| U6 | Met. Generation bumps only on `clear`/`set_all` (`waypoints.py`) |
| F3 | Phase `nil`, documented. See P2 |
| F4 | **P1** |
| F7 | Met. Same value |

**P1 (E4, U3): the F4 carry-over can bring back "return" on a same-base ramp.**
- A ground start first gets the route-only reading, with `phases=()` (`briefing.py` `mission_reading_from_route_result`). `body.py` (~4167) builds a tracker from it.
- The plan leaves that tracker ungated: no phases means no gate point, so `departed` is True. On the ramp it jumps to the landing index.
- When the phases arrive with the route unchanged, F4 carries that index and `departed` forward. The phase reads RETURN and `mission-phase-change` fires "return" before takeoff.
- Inference: today this is probably hidden. Route-only points carry a synthesised `basis` and `place_name=None`, so they likely never compare equal to the full reading's points. Then the carry-over never runs in the real flow either.
- Needed: carry over only progress made under the gate, for example gate the phase-less tracker on route index 0. Test the real sequence: same-base route-only reading on the ramp, then the full reading. The phase must read "departure".

**P2 (E1, user to acknowledge).** The phase is always `nil` on air starts. Test flights are usually air starts, so phase rules need a ground start to be seen. No conflict with U1–U6.

**Residual (inference, low).** If the pilot edits a Sent list so WP0 is not the base but the last point is, the gate passes at once on the ramp. `waypoint_reached()` then jumps to the last index. Sent lists normally start at the start location.

**Implementer note.** F7 adds a tuning entry. Regenerate and check `body-layer/config/defaults.toml`.
