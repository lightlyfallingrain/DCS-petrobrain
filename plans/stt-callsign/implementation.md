# STT callsign implementation

Implementer verified `c5d3363a2576f9b4339e58f8f93a94919f655b64`. Verdict **READY FOR REVIEW**.

- `<address:callsign>` emits a lowercase string for a short index, a two- or three-digit Soviet label, or a briefing NATO flight and member. Compact and split transcripts preserve identity and leading zeroes. Named callsigns also accept a separate two-digit numeral when STT normalization spells it out. The fixed Dragonfly flight-one vocabulary works without a briefing. A briefing flight digit is required for other NATO names, so Colt41 licenses Colt42 while Colt32 needs its own briefing entry.
- Body-layer reads named flight prefixes from the accepted compact briefing. The versioned rule push binds those prefixes to matching and prompt bias. A mission reset drops the old vocabulary. Route-only readings have no compact briefing and therefore supply no named mission prefixes.
- U1 is delivered. Dragonfly one addresses the tuned flight, and Dragonfly one plus a member digit addresses that numbered member. Audio-adapter requires a well-formed unsigned prefix and a command. It emits the existing flight or member address for body-layer roster and frequency checks. Radio STT bias includes Dragonfly.
- Standard verification passed for both subprojects, including format, lint, types, and fast suites. Audio-adapter passed 976 tests with one skip at the Dragonfly radio revision, including 77 radio cases. Body-layer passed 3,566 tests with six deselected and four expected failures at the prior verified revision. Dragonfly radio routing changes only audio-adapter. Tests cover loopback rule registration and snapshot replacement, briefing extraction and reset, and prompt bias. No live simulator checks were run.

Next action is independent review at the verified code revision.
