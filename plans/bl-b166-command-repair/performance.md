# BL-B166 — performance review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow` — self-review of the author's own
code, mitigated by measuring rather than reasoning.

### Performance Review
Batch: Stages 0–3 + Amendments 1 REVISED, 2 · `main` `2a8a4178` .. `8683d7b7`

Frequencies: `match_transcript` once per push-to-talk transmission (seconds apart); rule compile +
`digit_hazards` once per `PUT /rules` (start-up, rule-file change); body-layer `_handle_repair`
once per transcript, O(continuations) ≤ 64. No per-tick work added.

Measured with the real shipped rule set (33 rules from `body-layer/config/rules/*.lua`, read as
text), 200 runs each, branch vs `main` (`git archive`), harness can-fail probe asserted first (a
5 ms sleep must read ≥ 5 ms):

| transcript | main median / max | branch median / max |
|---|---|---|
| exact rule ("set mark snail bravo victor two nine") | 1.12 / 1.70 ms | 1.30 / 1.48 ms |
| legacy command ("scan left") | 1.13 / 1.36 ms | 3.40 / 5.25 ms |
| garbled long command | 1.12 / 1.68 ms | 5.75 / 7.62 ms |
| misheard fixed word | 1.16 / 1.74 ms | 1.71 / 2.19 ms |
| noise, 12 words | 0.84 / 1.11 ms | 3.18 / 3.60 ms |
| rule compile (whole set) | 69 ms | 79 ms |

Adversarial, 20 runs: 43–80-word garbles built from pattern words and digits, max 7.3 ms — the
backtracking is bounded (miss budget 0–1, one optional group per pattern).

### Findings

#### Continuations computed for every transcript with no exact rule match
- **Location:** `command_matcher.match_transcript` → `continuation_matches` (+ a second
  `match_rule_with_ratio` pass over every rule).
- **Risk:** raises a legacy command from ~1.1 ms to ~3.4 ms. Against whisper recognition (p90
  1.46 s, `audio-adapter/research/2026-09-19-whisper-model-sweep.md`) that is < 0.5 % of the
  utterance-to-action latency. Scales with holdable rules × pattern length; 2 holdable rules today.
- **Action:** MONITOR — re-measure if holdable rules pass ~10 (BL-B168's target forms).
- **Mitigation (if ever needed):** compute continuations only while body-layer holds a repair
  (a stateless "hint" field on the poll), or cache the exact-match result from `_match_rules`
  instead of re-running it.

#### Rule compile +10 ms
- **Location:** `compile_rules` (collision probes now run the sound resolvers) + `digit_hazards`.
- **Action:** none — once per rule push.

### Verdict
APPROVED — MONITOR (continuation cost vs number of holdable rules).
