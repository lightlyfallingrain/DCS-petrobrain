# Radio “say again”

Architect · 913f5302cce1626bb6c75aac71fa0d50802e703e · READY FOR ALIGNMENT

## Goal and acceptance

Apply E1–E6 in [alignment.md](alignment.md). Radio PTT plus “say again” makes the original sender repeat the exact words of the latest substantive transmission on the selected frequency. A flight's number-only check-in and trailing acknowledgements do not replace the full readback. The command can be repeated, plays with the original sender's voice and changes no orders, exchange state or report acknowledgements. With no matching message or the sender no longer on frequency, the radio stays silent.

## Design

1. Recognize the bare normalized phrase in `match_radio_transcript` with a dedicated `radio_say_again` token, as with the static flight check-in token. Include its words in the radio prompt. In `body.py` submit only unambiguous, bare requests with no fields through the existing RadioWorker. The reader for simulated wingmen never dispatches this token. Intercom keeps its existing handler.
2. On entering a mission, `RadioClient.poll` already receives the radio server's epoch and sequence and skips queued commands. Save that sequence as a recall floor. Include the epoch and floor in the repeat request to existing `POST /transmit`. Require a synchronized mission before sending. On radio service restart, discard the old cursor and only use the new epoch, for which the service started with empty history. The server requires matching epoch and a nonnegative integer floor. This avoids replaying prior mission or prior process speech and needs no roster protocol or mission database change.
3. In `WingmanSpeech.say` and `queue_reply`, mark an actual callsign-only line in transmission data. Compare the rendered line with `callsign(number)`, accepting the terminal period used by `readback`. Every flight status reply is substantive even on turns with `Reply.full` false. Conversely an offered full turn may have empty payload. Named mark reports address one member and get one full readback. Short flight mark replies use the standard number callsign. No scheduler flag or formatter API change is needed.
4. Radio stores the latest eligible line by its resolved frequency, under the existing lock, retaining sequence, original sender and resolved owner host. Bound history to 128 distinct frequencies, evict least recently updated. Do not retain structured report data. Include substantive Petrovich radio traffic and member traffic, even without wingman recipients. Ignore player lines, callsign-only lines, unresolved frequencies and repeat copies. Order by transmission sequence, independent of playback completion and of the audience ring.
5. Consume the player command in the service. Resolve selected frequency through the existing cockpit callback. Under the radio lock choose the highest sequence above the cursor within the existing frequency tolerance. Check that the selected member's original host lease and member frequency still match the requested net, or that the original sender is Petrovich, whose radio uses the cockpit. If unavailable, stay silent. Route/log the repeat as that original sender with only inert repeat metadata, and use the existing playback callback out of lock with no original correlation ID. Concurrent membership changes after the send use ordinary transmission snapshot semantics. Retain the normal player timeout for other commands. For this command, the existing 12 s speech request bound covers the adapter's 10 s bound and cockpit lookup. Audio blocks only the existing background radio worker for the bounded request, as with an outgoing Petrovich report.

## Stages and verification

Land recognition, command routing and service selection as one batch. Test exact radio recognition and intercom isolation, producer exclusion of both check-ins and no-content full turns, one repeat after multiple replies, Petrovich voice and removal of structured payload, subsequent change of speaker, another frequency, epoch and mission floor, retuned or departed sender, repeated requests and no eligible speech. Exercise a flight status exchange where Three's substantive reply has `Reply.full` false and supersedes Two's report. A later bare callsign leaves Three's report eligible. Exercise normal HTTP with a loopback playback double and run checks for audio-adapter, body-layer and radio. Verify the command map. Record the completed feature as RA-3.

## Decisions requiring user input

None. **Answered** by the request and the defaults recorded in alignment. Next, check design alignment and implement.
