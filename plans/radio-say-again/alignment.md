## Goal check

Goal Aligner · 99cd9e7652865d23c0b1d864fe103053a75a7992 · ALIGNED

The player can recover a missed radio call from the latest speaker or a particular wingman without reissuing an order.

### User expectations

- E1. Saying “say again” over radio gets one repeat of the latest full message from its original transmitter.
- E2. Callsign-only acknowledgements never replace that message. After Two reads back “Two, speed one hundred” and Three and Four answer with their numbers, only Two repeats the full line. A later substantive report from Three makes Three the next speaker.
- E7. “Three, say again”, “3, say again” and a recognized individual callsign such as “Dragonfly 13, say again” request Three’s latest full message. After Two, Three and Four each give their own status, Three repeats his own words even if Four spoke last. A later callsign-only reply from Three leaves his status eligible.

### Inferred defaults and evidence

- E3. Use the complete words originally transmitted, even if the player missed the ending. RA-2 distinguishes full readbacks from number-only replies and check-ins. Radio playback completion events are optional (radio/README.md). Requiring completed playback would defeat recovery on those setups.
- E4. Count substantive simulated radio speech, including automatic reports and Petrovich’s radio reports. Exclude player transmissions and intercom speech. Keep intercom “say again” separate. Radio routes Petrovich and wingman voices separately (flight_radio/service.py).
- E5. Use the current mission and selected radio frequency. Silence fits existing radio behavior when there is no eligible message or its sender is unavailable or off frequency (wingbrain/radio.py). Another crew member cannot answer for them.
- E6. Repeating speech preserves the original information without issuing orders, sharing data again or triggering new acknowledgements. A second request can recover the same words.
- E8. The same mission and frequency limits apply to a directed request. If the requested sender has no eligible message or is unavailable, no other speaker answers. Invalid addresses cannot turn into bare requests. Repeats do not replace the latest original message, so after the E7 example a bare request still recovers Four’s status.

The existing radio matcher resolves numbered and Dragonfly addresses to flight members. Flight-wide addressing is outside this request. No blocking question.

## Plan check

Goal Aligner · 99cd9e7652865d23c0b1d864fe103053a75a7992 · CONCERNS

The prior plan covers E1–E6. Its bare-only recognition and single latest message per frequency cannot recover Three’s report after Four speaks. Revise the plan for E7–E8 and include interleaved status reports, callsign-only replies, and absent or invalid addresses in the checks.
