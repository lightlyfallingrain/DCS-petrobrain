# Initial Lua radio review

Reviewer assessed `2a3d7872301d6994a4259c83bf0404987cea00e6` at handoff `7eeeb4450850a077be1e757e7f551a2005b6987b`. **NEEDS REVISION.**

## Required findings

1. **E1, U1.** Lua rounds the stored position before snail conversion in `body-layer/src/rules/engine.py:876`. The shipped send rule with a Caucasus mark at x = -5239.783201155922, z = 115298.26840071048 sends `36T YQ 1-2-8`. The former direct conversion of that position returns `36T YQ 1-2-9`. Preserve the exact DCS position until the projection quantizes it. Check a boundary point through the shipped rule.
2. **E2–E3, U1 and U2.** An unsupported aircraft can stay on the startup fallback indefinitely. `aircraft-layer/dcs-export/Petrobrain/radio.lua:13` emits no state for a profile without mapped radios, so the session remains awaiting a cockpit sample. The mission parser recognizes R-863 presets for Mi-8MT, which has no radio export mapping. Resolve an unsupported aircraft to an explicitly disconnected path, or admit the fallback only when the supported aircraft is known. Exercise the unsupported-aircraft path through the routing seam.
3. **E2, U1.** `radio/src/flight_radio/service.py:123` identifies preset offers by mission sequence alone. The DCS Hook starts its local sequence at zero and the collector accepts new, non-replayed mission events with a reused number. A new Export session can therefore use a prior session's live preset lease if sequences match. Bind preset offers to a current mission identity that also distinguishes reused sequences, with a stale-offer regression.

## Verification

Independent format, lint, types, collection and changed-file checks passed for all three subprojects. Body-layer had 3,941 passes, one skip and four expected failures. Aircraft-layer had 1,412 passes. Radio had nine passes. Changed Export Lua parsed under Lua 5.1 and the command map was current. No live DCS check ran.

The implemented mark receipt and audible receive checks correctly separate delivery from local playback. The later user direction around every cross-actor command needs a separate boundary review. Current peer-generated speech is radio-routed, while `RadioClient.poll` discards peer command rows.

Next action is implementation fixes and independent re-review, including the later command scope once aligned.
