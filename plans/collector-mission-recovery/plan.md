# Collector mission recovery

Architect assessed `81eb71a8`. **READY FOR IMPLEMENTATION**.

## Goal

Restore the active mission start, mission file access and matching roster when the collector comes online during a sortie. Continue the same mission sequence so running body-layer processes keep their mission identity. A fresh “Flight” can reach Two once the normal frequency and radio prerequisites are available. Support late census, empty flights, packet loss and a wingman lost before recovery.

## Design

1. Keep the existing push on mission start, initial census and stop. Cache the original mission-start payload in the hook until stop. Retain the census rows and original slot numbers in mission scripting state with the existing flight mapping.
2. Add a fixed `{"op":"mission_state"}` request from the collector's existing mission-start UDP socket to the configured wingman hook address. Enable it from collector startup. In the receiver's existing loop, use a socket timeout and monotonic deadline to request at most once per second while the event or matching roster/stop is missing. Socket timeout is a retry opportunity. Ordinary input, shutdown and legacy direct receiver callers retain their behavior. A send failure gets another opportunity at the same bounded rate.
3. Accept the fixed operation in the existing loopback command drain. Coalesce each frame and limit replies to once per second. Publish the cached metadata on the existing mission-start channel and, once census exists, publish a roster with the same sequence and category. Use a fixed read-only mission-scripting chunk to check live units against the initial census. Keep original slot numbers in the roster. Exclude an explicitly absent, non-existent or dead wingman and an original AI member now occupied by a player. An empty surviving roster is valid. Retry when the scripting query itself fails. Keep the existing steering table and setup census intact. Stop clears the cached payload and disables replies.
4. Distinguish replies with an optional UDP replay flag. The mission-start API serializes replay provenance as `recovered=true` and omits that field for ordinary events. Parse them with the existing event and roster validators. For a mission event already cached at the replay's sequence, keep the original receipt time and skip file resolution. For a roster or stop already cached at the replay's sequence, preserve that entry and receipt time. Ordinary start/roster/stop packets keep existing precedence and behavior. The updated hook's ordinary packets remain compatible with older collectors. An old hook can still do ordinary startup, and cannot answer the new request.
5. Body-layer adopts a first recovered event after empty polls, loading the route and presets through the existing adoption path without firing mission-start actions. A known mission sequence and ordinary first start retain existing behavior. The roster HTTP shape is unchanged. The manager normally remembers lost wingmen for this mission, but a fresh manager has no prior sighting with which to recognize a dead unit. DCS filters the recovered roster because body-layer's `_absent` explicitly ignores a missing unit before its first sighting. Keep the original census positions because the hook's goal routing uses the initial number-to-unit mapping. Existing player-slot/group switching and cross-DCS-process sequence behavior are outside this repair.

## Verification

- Use real loopback UDP to show an empty fresh receiver requesting state, recovering metadata, mission-file key and delayed roster, retrying after partial delivery, and stopping requests after the matching state arrives. Repeat with a second fresh receiver during the same simulated mission.
- Exercise the Lua hook with a stubbed clock, DCS bridge and socket. Verify reply throttling, original sequence and slot numbers, absence of removed members, empty-roster success and no response after stop. Verify replay leaves active steering state intact.
- Check normal start, duplicate replay without extra file processing or timestamp changes, stop and next mission. Run aircraft-layer checks and Lua 5.1 syntax checks for the hook and changed embedded chunks.
- Request handling uses the existing frame callback. AC line-of-sight research identifies pauses as a frame-callback limit. Automated evidence should cover resuming callbacks after a gap. Live pause timing is unverified. Deploy the new collector and canonical Saved Games hook together.

## Decisions Requiring User Input

**Answered.** Automatic recovery in the active sortie is the agreed outcome. The one-second retry and reuse of the existing loopback channel are implementation choices.

Next action: implement and verify against this plan.
