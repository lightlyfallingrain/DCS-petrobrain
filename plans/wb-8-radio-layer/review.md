# WB-8 independent review

Role: Reviewer
Assessed revision: `241ad7e33f577835eb46c40966a5857e42f5ac30`
Verdict: **NEEDS REVISION**

## Required

- Bump the deployed Export version in `aircraft-layer/dcs-export/Export.lua` and the matching
  collector expectation in `aircraft-layer/src/collector/server.py`. The loader adds a module and
  wire message but both stamps remain `2026-12-24`. A pre-WB-8 copy can report a version match
  while producing no radio state. Verify stamp parity and document the need to deploy the
  updated Lua bundle in the feature setup instructions.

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

## Setup clarity

- The radio README could give the launcher env keys `OPT_BODY_LAYER_RADIO_URL` and
  `OPT_BODY_LAYER_WINGMAN_FREQUENCY_HZ` and state that both options must be enabled together.
