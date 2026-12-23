# launch-authorized trigger

Base: `experiment/codex` 6c705d0d.

## Goal

Fire effector trigger `launch-authorized` promptly when the 9K113 LAUNCH PERMITTED lamp (arg 962) has been lit for 1 s continuously. Trigger only: no rule, no sequence file, no effector.

## Non-scope

Automatic launch, aim/station/range gates, payload or operator-station readback (the paused `feature/codex-auto-launch` branch's other parts). A faster body-layer poll rate. Recovering a lost push.

## Design (U2: aircraft layer detects and pushes)

```
sight.lua, every frame (9K113 aircraft)   lamp lit continuously >= 1 s, once per lit interval
   │ line {"t","launch_authorized":true,"lit_since"} sent that frame (send-on-event, like ptt)
collector server.py                       parse -> on_launch_authorized callback
   │ JsonEventSender (PlaybackEventSender's queue/worker, generalised)
   │ POST http://$BODY_LAYER_IP:7806/aircraft/events  {"type":"launch_authorized","t","lit_since"}
body AudioEventsApiServer (same listener)  inbox.put_launch_authorized -> wake
   │ poll runs at once (existing AA-B10 wake)
body poll, 9K113 block                    drain; 9K113 equipped, |t - t_sim| <= 5 s, new lit_since -> fire
```

- Lamp timing is the codex branch's `sample_launch_permission`, ahead of the hands-off gate (the lamp is the cockpit's own). An unreadable or out-of-range value is dark; model time running backwards starts a new interval; `on_stop` resets.
- The 1 s hold is an aircraft-layer Lua constant (`LAUNCH_AUTHORIZED_HOLD_S`): the detector owns it.
- The listener gets a second path rather than a second server; `/audio/events` keeps only audio types.
- Body dedups by `lit_since` (a re-sent or duplicated event never fires twice) and drops events > 5 s from its model time (another mission).
- No fallback: a failed POST is logged once per outage by the sender; that interval's trigger is lost.
- `--body-events-url` unset (no `BODY_LAYER_IP`) → collector sends nothing. Export version bumped to 2026-12-24; an older Export.lua sends no line.

## Decisions Requiring User Input

- **U1 Answered (2026-12-24):** time the lamp with the paused codex branch's per-frame Lua code, but only fire the event.
- **U2 Answered (2026-12-24):** option B: the aircraft layer notices the lamp lit 1 s and pushes the event to body-layer (fast path), not body-side polling of lamp state.
- Trigger name `launch-authorized` follows the kebab-case trigger convention (user wrote `launch_autorized`).

## Verification

Lua: hold boundary, once per interval, dark/unreadable frame, rewind, stop, hands-off. Collector: line parse, malformed line, event POST shape. Body: event parse/validation, wake, real poll-loop firing, dedup, stale drop, non-9K113. Full aircraft-layer and body-layer suites, `luac5.1 -p`.
