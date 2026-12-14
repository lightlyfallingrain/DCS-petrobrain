---
name: bl19-set-mark-cost-shape
description: BL-19 Set Mark (Stages 1-6 + fix rounds) measured -- the plan's own flagged risk (R2, a 26-letter word-set x2 in compile_rules) adds only ~5.75ms to compile_rules against a 5.0s PUT timeout; resolve_snail's worst-case 7-zone pyproj enumeration is 0.07ms/call; everything else is folded into already-negligible match_transcript numbers.
metadata:
  type: project
---

Measured 2026-12-11, `feature/bl19-set-mark` @ `1a754ccc`. Full report:
`plans/set-mark/performance.md`.

## The one thing worth remembering: R2's own flagged risk did not materialize, confirmed by direct measurement

The plan (`plans/set-mark/plan.md` R2) worried the 26-letter phonetic-alphabet word-set in
`set_mark_snail` (two of them, `letter1`/`letter2`) might multiply `compile_rules`'s existing
O(n²·p²) collision-check cost (`[[bl17-multi-pattern-cost-shape]]`) materially, against the
5.0 s `PUT /rules` timeout. Measured against the real, full shipped rule set (29 rules across
`flight.lua`/`fence.lua`/`briefing.lua`/`marks.lua`): **16.85 ms total, of which marks.lua's own
four rules (including both 26-word word-sets) add only ~5.75 ms** over the 25-rule baseline
(11.10 ms). ~0.3% of the timeout. Not a risk at this project's real rule count.

**Technique note, reusable for any `compile_rules`-shape benchmark**: `compile_rules` takes plain
`(id, patterns: tuple[str, ...])` tuples -- no `lupa`/Lua sandbox needed to benchmark it against
real pattern text. Pull the real pattern strings straight out of the `.lua` source by parsing each
`when.speech(...)` call's own paren-balanced block (a small regex/brace-matching script is enough;
see `plans/set-mark/performance.md`'s "Method" for the shape) rather than standing up the whole
Lua sandbox just to get compile-time text.

## `resolve_snail`/`offset_from_mark`: pyproj transforms are cheaper than the plan's own worry assumed

Worst-case candidate enumeration (Kola, 7 UTM zones x up to 2 MGRS bands per D6's own table) with
real `pyproj`-backed `dcs_coords` coordinate transforms, synthetic Kola-sized `Region`: **0.071 ms/
call** for `resolve_snail`, **0.006 ms/call** for `offset_from_mark` (50-call average, fresh
`body-layer` venv). Runs once per spoken `set mark from`/`set mark snail` command (human-paced),
never per poll. Not a credible risk even at the worst-case zone/band enumeration this project's
geography produces.

## Everything else folded into already-negligible numbers, no separate measurement needed

- `match_pattern_with_ratio`'s new per-attempt `local_words = list(words)` copy (Amendment 2's fix
  for a splice-mutation bug in `_consume_heading`) is bounded by one short transcript's word count
  x rule/pattern count, both tiny -- already inside the sub-1.2 ms `match_transcript` numbers
  measured for `set_mark_snail`/`mark_here`/`set_mark_from` hits and free-speech/legacy misses
  against the real 29-rule set. No separate delta visible.
- `normalize_for_match`'s new decimal-point `re.sub` (one regex pass per transcript) and
  `_consume_heading`'s mid-match digit splice: same posture, folded into the same numbers, no
  measurable risk at this transcript length.
- `body.py`'s `ownship_history` ring buffer (`OWNSHIP_HISTORY_DEPTH`, tunable 3-60, default 10) is
  an O(1) `deque.append` once per poll, same shape this codebase's `_terrain_sent` ring already
  uses. `ownship_at_or_before`'s lookup is a bounded scan over at most 60 samples, called once per
  `mark.here()` (human-paced), not per poll.

## Harness probe used this pass

Wrapped `rule_patterns.parse_pattern` to sleep 1 ms per call before trusting the `compile_rules`
baseline number -- wall time rose from 16.9 ms to 62.0 ms for 34 total patterns (~1 ms/pattern,
matching the injected amount), confirming the harness is sensitive to real cost rather than
measuring a zero (`[[feedback_benchmarks_must_be_able_to_fail]]`).
