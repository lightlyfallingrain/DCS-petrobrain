# STT callsign performance and security review

Performance & Security reviewed `27b0b681bf382e5d3208d0fe27bf10d31dee9445`. Overall verdict **APPROVED**.

- **Performance approved.** Named exact matching uses one set lookup and at most two digits. A local benchmark of a single callsign template at 1, 41 and 677 flight prefixes measured 3.4, 3.4 and 3.5 µs for matching, and 19, 22 and 78 µs for an alignment case that scans the prefixes. Briefing parsing and prompt refresh use the existing lifecycle. Rule pushes reuse the existing version retry and add a push when briefing vocabulary changes.
- **Security approved.** The rules endpoint validates names against an ASCII letters-and-digit format before swapping the snapshot. Accepted names and recognized callsigns travel as data through the existing prompt, slot and rule interfaces. No new endpoint, binding or execution mechanism. The existing HTTP exposure assumptions still apply.
- Independently ran 198 audio adapter rule-pattern and rules API tests and 59 body-layer briefing and audio-client tests. All passed. Measurements cover text matching without Whisper or a live simulator. U1 radio routing is outside this revision.

Next action is independent Definition of Done verification.
