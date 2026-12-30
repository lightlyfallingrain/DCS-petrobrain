# Implementation

Implementer · 66c1866b · Ready for independent review

- E1–E2. The Hook captures bursts and individual launches on every side when either endpoint is within the inclusive 10 km horizontal player bubble. Record updates preserve the start-time endpoint IDs, positions, and classes. The collector groups records by initiator and preserves distinct launches. DCS weapon instance correlation uses its runtime object handle ID when present. [DCS object identity](https://wiki.hoggitworld.com/view/DCS_func_getObjectID)
- E3. The collector treats a correlated DCS hit as positive evidence. An ended record settles after ten mission seconds. The record then remains available until an explicit, mission-scoped acknowledgement. A launch without a DCS weapon handle has an unknown end and remains pending through the mission unless it can be resolved.
- E4. The running body poll parses and acknowledges the separate raw record page. The existing emitter, own-weapon, LOS and clock paths remain available, and no new observation enters crew perception or behaviour.

Aircraft-layer verification passed with 940 tests. Body-layer verification passed with 3,804 tests and four expected failures. Both included formatting, lint, types and collection. Lua 5.1 parsed the top-level Hook and both mission chunks. Tests exercised the mocked Hook, actual UDP and HTTP acknowledgement, class and bubble handling, concurrent launches and a late hit. A separate loopback check exercised the actual body client with the aircraft server.

Live DCS timing and field availability remain unverified. A false hit flag records the absence of a correlated hit and cannot establish a confirmed miss. The wire uses the existing best-effort UDP transport. Next action is independent review at the tested revision.

## Review corrections

Implementer · 565ab37b · Ready for independent re-review

- Preserve excluded gun bursts as internal correlation candidates and suppress their wire updates. A compatible excluded burst can prevent an ambiguous hit from marking an older admitted burst.
- Retire the previous mission identifier at transition. Delayed packets for a retired mission leave the current generation intact.
- Rotate pending entries across bounded reads. Preserve FIFO delivery for final records and leave one slot for pending records during a sustained final backlog.

The aircraft-layer changed-file verification and Lua 5.1 syntax checks passed. Regression cases cover the excluded successor burst, a delayed packet after reset, and fair pending pages without releasing final records until acknowledgement. Body-layer code is identical to the already verified revision. Next action is independent re-review.

## Crew-poll latency correction

Implementer · 1b32c33b · Ready for independent performance recheck

The existing firing summary remains on its current timeout. The added record GET and ACK share a 100 ms socket timeout budget, or the configured client timeout if shorter. The ACK uses only the remaining time. If GET or ACK times out, the next crew poll can read and acknowledge any final records still retained by the collector. Python applies socket timeouts to blocking network operations, so the shared budget is not an absolute deadline against a peer that continually sends partial data.

Changed-file body-layer verification passed. Loopback coverage stalls GET and ACK independently and checks each returns within half a tick. The successful ACK test checks that the POST receives only the remaining budget. The actual body client also read and acknowledged a final over loopback against the aircraft server. Next action is independent performance and security recheck.
