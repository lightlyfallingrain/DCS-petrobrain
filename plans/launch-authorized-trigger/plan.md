# launch-authorized trigger

Base: `experiment/codex` 6c705d0d.

## Goal

Fire effector trigger `launch-authorized` when the 9K113 LAUNCH PERMITTED lamp (arg 962) has been lit for 1 s continuously. Trigger only: no rule, no sequence file, no effector.

## Non-scope

Automatic launch, aim/station/range gates, payload or operator-station readback (the paused `feature/codex-auto-launch` branch's other parts).

## Design

```
sight.lua (per frame, 9K113 aircraft only)  sample_launch_permission(t) -> lit-since
sight-servo line (5 Hz)                     + launch_permission_lit_s (null when dark)
collector SightServoState                   + launch_permission_lit_s
body-layer poll (1 s)                       launch_authorized_edge: lit_s >= LAUNCH_AUTHORIZED_HOLD_S
                                            and interval start (t - lit_s) not yet fired -> fire
```

- Lamp timing is the codex branch's `sample_launch_permission`, moved ahead of the hands-off gate (the lamp is the cockpit's own).
- Interval identity by start time: a dark frame between two body polls still makes a new interval.
- Sample skew > 0.5 s from the poll's model time is ignored (stale cache after a mission restart).
- Export version bumped to 2026-12-24; an older Export.lua sends no field and the trigger never fires.

## Decisions Requiring User Input

- **U1 Answered (2026-12-24):** time the lamp with the paused codex branch's per-frame Lua code, but only fire the event.
- Trigger name `launch-authorized` follows the kebab-case trigger convention (user wrote `launch_autorized`).

## Verification

Lua timing (contiguous, dark frame, unreadable, rewind, stop, hands-off), schema round trip, edge unit tests (boundary, once per interval, unseen dark frame, stale/malformed), real poll-loop firing test. Full aircraft-layer and body-layer suites, `luac5.1 -p`.
