# Collector mission recovery completion

DoD assessed `b0c2d8cdad512f807f169b5d2a36d59d31ca7c1d`. **FAILED.**

- The collector restores the original mission sequence and roster. The Lua recovery query preserves original slot identities and steering. The implementation and risk reviews were approved, and WB-2 documents collector recovery.
- E3 remains open for body-layer running before the first replay. The collector consumes the wire replay marker without exposing it through the mission-start API. I passed a replay datagram through the receiver and confirmed its HTTP payload lacks the marker. With the actual body-layer mission check, an initial null followed by that payload reset mission state and armed both mission-start triggers. Same-sequence recovery after prior adoption remains covered and safe.
- Ruff format and lint, aircraft-layer mypy, direct Lua 5.1 parse, Git whitespace and three body-layer first-event tests passed. The full aircraft-layer suite was still running when the functional failure was established. Live DCS was outside this verification.
- Next action is to carry replay provenance through the mission-start API and adopt a first recovered event without triggering a mission launch. Recheck ordinary launch and known-sequence recovery, then repeat independent verification at the repaired revision.
