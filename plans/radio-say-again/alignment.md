## Goal check

Goal Aligner · af88a1650b709a66b174d549b3474888e43a3da5 · ALIGNED

The player can recover a missed radio call without identifying the speaker or reissuing an order.

### User expectations

- E1. Saying “say again” over radio gets one repeat of the latest full message from its original transmitter.
- E2. Callsign-only acknowledgements never replace that message. After Two reads back “Two, speed one hundred” and Three and Four answer with their numbers, only Two repeats the full line. A later substantive report from Three makes Three the next speaker.

### Inferred defaults and evidence

- E3. Use the complete words originally transmitted, even if the player missed the ending. RA-2 distinguishes full readbacks from number-only replies and check-ins. Radio playback completion events are optional (radio/README.md). Requiring completed playback would defeat recovery on those setups.
- E4. Count substantive simulated radio speech, including automatic reports and Petrovich’s radio reports. Exclude player transmissions and intercom speech. Keep intercom “say again” separate. Radio routes Petrovich and wingman voices separately (flight_radio/service.py).
- E5. Use the current mission and selected radio frequency. Silence fits existing radio behavior when there is no eligible message or its sender is unavailable or off frequency (wingbrain/radio.py). Another crew member cannot answer for them.
- E6. Repeating speech preserves the original information without issuing orders, sharing data again or triggering new acknowledgements. A second request can recover the same words.

No blocking question. The user requested the bare phrase. Additional addressed recall behavior is unspecified. Next, the architect should trace the bare phrase through radio recognition and verify coverage of the different speakers and callsign formats.
