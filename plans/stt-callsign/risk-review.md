# STT callsign performance and security review

Performance & Security reviewed `6728d215c99aba92f1ce8f5ddd696a98330eb3fc`. Overall verdict **APPROVED**.

- **Performance approved.** Named exact matching uses one set lookup and at most two digits. A local benchmark of a single callsign template at 1, 41 and 677 flight prefixes measured 3.4, 3.4 and 3.5 µs for matching, and 19, 22 and 78 µs for an alignment case that scans the prefixes. Briefing parsing and prompt refresh use the existing lifecycle. Rule pushes reuse the existing version retry and add a push when briefing vocabulary changes.
- **Security approved.** The rules endpoint validates names against an ASCII letters-and-digit format before swapping the snapshot. Accepted names and recognized callsigns travel as data through the existing prompt, slot and rule interfaces. No new endpoint, binding or execution mechanism. The existing HTTP exposure assumptions still apply.
- Independently ran 198 audio adapter rule-pattern and rules API tests and 59 body-layer briefing and audio-client tests. All passed. Measurements cover text matching without Whisper or a live simulator.

- **Dragonfly radio approved.** Address parsing and raw-token validation occur before command matching. The fixed form maps to the existing flight or member type and retains downstream frequency and recipient checks. Invalid recognized Dragonfly prefixes return a miss before unaddressed matching. The parser-only benchmark measured about 5 µs for the existing flight form and 12–13 µs for Dragonfly flight and member forms. All 77 radio-channel tests passed.

Next action is independent Definition of Done verification.
