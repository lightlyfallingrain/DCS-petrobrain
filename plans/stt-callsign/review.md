# STT callsign review

Reviewer assessed `b0543c304fd13a0f0d424eefee973ffebbc0a49b`, code at `91507166309218958536a87d523b980f9bb767de`. Verdict **NEEDS REVISION**.

## Required finding

- `audio-adapter/src/rule_patterns.py` drops briefed named callsigns where STT renders the two digits as a space-separated numeral `10`, `11` or `12`. `normalize_for_match` maps those tokens to `ten`, `eleven` or `twelve`. `_consume_callsign` handles those names only as first-token flight indices, never within a named callsign. Independently reproduced `Springfield 12 echo three` and `Dragonfly 12 echo three` missing while `Springfield12 echo three`, `Springfield 1 2 echo three`, and `Colt 42 echo three` resolve. Preserve the same identity across joined, digit-by-digit, and spaced numeral forms. Add end-to-end coverage for the affected normalization branch.

## Verification

- 376 adapter and 59 body tests passed in the targeted rule, command matcher, audio client and briefing suites. The parser accepts complete normalized values, rejects unknown NATO flights and malformed lengths in the tested shapes, and preserves separate member digits. Rule registration replaces the old named vocabulary on a successful snapshot update. The body hook clears vocabulary on mission reset and re-pushes accepted briefing changes. Radio routing remains outside the approved U1 scope. Live simulator checks were outside this review.

Next action is implementation correction and independent recheck.
