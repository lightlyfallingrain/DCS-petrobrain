# BL-B175 Stage 1: tiered first-pass prompt (no spelling alphabet) vs today's fitted prompt

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Date:** 2026-12-18 · whisper.cpp (Homebrew `whisper-cli`), `ggml-small.en`, Apple Silicon · the
user's own voice · shipped rules at `main` `1727a265` (33 rules) · script: session scratchpad
`tier_bench.py` (not kept; method below).

Answers the plan's Stage 1 gate (`plans/bl-b175-whisper-vocabulary/plan.md`, U2: no new WRONG
command and ok ≥ today's).

## Prompts

| prompt | tokens | what is left out |
|---|---|---|
| **A_main** — today's (`[[BL-B130]]` fitter on `main`) | 220 | foxtrot juliett november romeo sierra yankee (the other 20 IRSA words stay in) |
| **D_tiered** — this branch, not flying | 187 | the whole IRSA alphabet; nothing else cut |

D is identical when flying: at 187 of 220 tokens nothing needs cutting (the goal check estimated ~186).

## Headline

| corpus | prompt | ok | miss | WRONG |
|---|---|---|---|---|
| raw (252, token-keyed, `stt_bench._match_token`) | A_main | 238 | 4 | 10 |
| | **D_tiered** | **240** | **2** | 10 |
| bl17-stage3c (164, phrase-keyed, real rules) | A_main | 131 | 28 | 5 |
| | **D_tiered** | **133** | **25** | **6** |

**U2's line is not met on bl17-stage3c:** one more WRONG (two new, one removed). Everything else is
better: +4 ok and -5 miss over both corpora.

## Every clip whose outcome changed

| corpus | clip | A_main heard → result | D_tiered heard → result |
|---|---|---|---|
| raw | scan_full_0 | "it's kind of full" → miss | "scan full" → **ok** |
| raw | scan_full_1 | "This is kind of full." → miss | "Scan full" → **ok** |
| 3c | heading_zero_nine_zero_2 | "heading 090" → miss | "heading zero nine zero" → **ok** |
| 3c | hold_altitude_2 | "altitude" → miss | "hold altitude" → **ok** |
| 3c | hold_altitude_3 | "altitude" → miss | "hold altitude" → **ok** |
| 3c | turn_left_thirty_0 | "turn left" → WRONG (left, no degrees) | "turn left turn" → miss |
| 3c | level_flight_2 | "ready flight" → miss | "right flight" → **WRONG** `point` right |
| 3c | silence_is_golden_0 | "silence is golden." → ok (no command) | "silence golden" → **WRONG** `hvrt_hold` |

**Deterministic, not noise:** the three clips that crossed into or out of WRONG were each re-decoded
three times with each prompt and gave the same text every time.

Both new WRONGs are the matcher accepting a mishearing, not whisper hearing a different command:
"right flight" scores as `point` right, and "silence golden" (a free-speech guard sentence with
"is" dropped) scores as `hvrt_hold`. Any prompt change moves a few clips, and these two clips are
where this one exposes matcher false-accepts. The other 10 + 5 WRONGs are the same in both (the
raw "look left/right" clips are labelled for an older vocabulary).

## Decision

**Keep D_tiered** (user, 2026-12-18: *"A"*). Net +4 ok and -5 miss outweigh one extra WRONG,
because both new WRONGs are matcher false-accepts with small effect (`hvrt_hold` acts only in HVRT
mode; `point` only turns his look). The false-accepts are filed as [[AA-B9]].
