# BL-B171 — performance

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Main loop performing the role (`/non-agentic-workflow`); self-review of its own code, measured
rather than reasoned.

### Performance Review
Batch: Stages 1–5 · `f60100dd`..`dee99b33`

Frequency: everything changed runs **once per recognised clip** (pilot keys the ICS — seconds
apart at most), after whisper's ~1.5 s recognition. Nothing per tick.

Measured: every logged say-again/fallthrough (107) plus a 17-word garbled long command, through
`match_transcript` with the shipped rules (scratch harness), `main` vs branch:

| | mean | worst |
|---|---|---|
| `main` | 3.7 ms | 6.0 ms |
| branch | 11.9 ms | 18.4 ms ("Metrovids describe right") |

### Findings

#### Likely match on every rule
- **Location:** `rule_patterns.likely_match` (now all ~38 rules, not 3), miss path only.
- **Risk:** bounded backtracking, one literal miss; ≤ 18 ms worst against a 1.5 s STT step.
- **Action:** MONITOR — rule count grows with BL-B172/B174; the existing
  `test_cost_on_the_longest_pattern` (50 ms bound) and `test_cost_on_the_miss_path` pin it.

#### Phrase-by-sound pass
- **Location:** `command_matcher.rank_sound_candidates`, miss path only, after the rule passes.
- **Risk:** one word-aligned score per template (~2 ms). Templates and their keys are prebuilt;
  `sound_key` per heard stretch is recomputed per template — cheap at this size.
- **Action:** MONITOR. If BL-B174 calls it for its top-N, it is already one ranked list.

#### Template build
- **Location:** `_sound_templates()` at module import.
- **Risk:** ~80 ms once at adapter start (was on the first missed transcript in flight — moved in
  the review loop).
- **Action:** none.

#### Body-layer clarification
- **Location:** `_handle_clarification` / `_open_clarification`.
- **Risk:** constant work per transcript (one `None` check when idle; ≤ 3 alternatives × reply words
  `difflib` when open).
- **Action:** none.

### Verdict
APPROVED
