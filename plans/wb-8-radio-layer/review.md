# WB-8 independent review

Role: Reviewer
Assessed revision: `2ed067e2b3d0aeaf7aa31b5200cb72cb0c4974be`
Verdict: **APPROVED**

The Export and collector now agree on `2026-12-27`, which distinguishes the updated Lua bundle
from the baseline. The radio setup links to the Windows deployment procedure and documents both
launcher options.

## Evidence

- Traced U1–U9 through aircraft-specific TX/RX resolution, per-seat SPU-8 selectors and gain, the
  radio service, recipient-scoped rules, and frequency-tagged playback. The active Mi-24 preset
  is read via the shared radio device. Live readout and native audio behavior remain unverified.
- Standard Mac and WSL audio scripts both use the collector sink. Both launcher service lists
  include radio. Its run script passes the existing collector and audio-adapter addresses. The
  launcher passes the optional body-layer URL and frequency through its existing flag mechanism.
- Independently passed radio format, lint, types and 4 tests, 60 focused aircraft tests and 40
  wingbrain radio tests. Reproduced the collector bind failure and both flight-law digest
  failures on the unchanged baseline. The diff passed `git diff --check`.
- Independently passed 74 aircraft parity, telemetry, radio and playback tests on this revision.
  Lua 5.1 syntax and the fix diff check passed.
