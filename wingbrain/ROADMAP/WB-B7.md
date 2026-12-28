# WB-B7 — Incoming fire detection

- [x] **WB-B7 — Incoming fire detection research** #status/done

Petrovich's [firing event hook](../../aircraft-layer/dcs-export/petrobrain-firing-events-hook.lua)
uses `S_EVENT_SHOOTING_START` for gunfire and reduces the event target to a
`targets_ownship` flag. The [closed firing probe](../../docs/acceptance/2026-09-24-damage-and-firing-probes.md)
observed a ground gun event naming the player aircraft. Petrovich's
[firing visibility work](../../body-layer/ROADMAP/BL-B72.md) uses firing as
a visual cue. Its [urgent call path](../../body-layer/src/belief/speech.py)
has test injection only for threat alerts.

| DCS evidence | What Wingbrain could infer |
| --- | --- |
| [Gunfire start](https://wiki.hoggitworld.com/view/DCS_event_shooting_start) with an event target | The burst was aimed at that unit. Wingbrain would need the target's identity for per-aircraft attribution. Availability for AI wingmen is unverified. |
| [Weapon launch](https://wiki.hoggit.us/view/DCS_event_shot) with a [guidance target](https://wiki.hoggitworld.com/view/DCS_func_getTarget) | A reported guidance target can identify the intended recipient. A launch without a target gives no recipient. The existing hook exports launch position for firing visibility. |
| [Hit](https://wiki.hoggit.us/view/DCS_event_hit) | The named unit was hit. Evidence arrives after impact. |

Follow-on behavior is specified in
[BL-B185](../../body-layer/ROADMAP/BL-B185.md), [[WB-B6]] and [[WB-B10]].
