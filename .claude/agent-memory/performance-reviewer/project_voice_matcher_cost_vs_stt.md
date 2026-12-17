---
name: project_voice_matcher_cost_vs_stt
description: audio-adapter match_transcript costs ~1-8 ms per transmission (BL-B166, 33 rules) vs ~1.5 s whisper recognition -- matcher work is not the voice latency budget
metadata:
  type: project
---

Measured 2026-12-17 (BL-B166 perf pass, real 33-rule set, branch vs main via `git archive`):
`match_transcript` median 1.1 ms on main; with BL-B166's likely-template/partial/continuation
passes 1.3-5.8 ms, max 7.6 ms, adversarial 40-80-word garbles <= 7.3 ms. Whisper `small.en`
recognition p90 is 1.46 s (`audio-adapter/research/2026-09-19-whisper-model-sweep.md`).

**Why:** a matcher change looks expensive in isolation (3x) and is still < 0.5 % of the latency
the pilot feels.

**How to apply:** judge matcher cost against recognition time, not against the old matcher; the
quantity that scales is holdable rules x pattern length (continuation spans) -- re-measure when
that grows (BL-B168 target forms).
