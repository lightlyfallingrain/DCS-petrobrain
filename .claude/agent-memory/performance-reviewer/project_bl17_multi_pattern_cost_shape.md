---
name: bl17-multi-pattern-cost-shape
description: BL-17 multi-pattern stage (D21-D25, several spoken patterns per rule) measured compile_rules' collision pass scaling to O(n^2 * p^2) in rule count n and patterns-per-rule p, not just O(n^2) -- real numbers and the 5.0s PUT-timeout margin at several (n,p). Extends [[bl17-stage3-4-cost-shape]], does not replace it (that memory's own precompute fix is what keeps this stage's n^2 factor from regressing further).
metadata:
  type: project
---

Measured 2026-12-11, `feature/bl17-multi-pattern` @ `4f6a52f6`, plain stdlib Python 3.15 (no venv
needed -- `audio-adapter` is stdlib-only). Full report:
`plans/speech-rules/performance-multi-pattern.md`.

## The shape: compile_rules' existing O(n^2) pass now also scales ~p^2 in patterns/rule

D24 widened `CompiledRule` from one pattern to a tuple, and every rule-level function
(`generate_samples`, `_perturbed_sample` -> `_samples_with_perturbation`, `_own_ratio`,
`match_rule_with_ratio`) now unions/maxes across a rule's own patterns. Each of those is called
inside `compile_rules`'s `C(n,2)` rule x rule pass (`[[bl17-stage3-4-cost-shape]]`'s own fix
already memoized the per-rule sample set *across* pairs -- that memoization is intact and
confirmed by reading `samples_by_id` in `compile_rules`, still built once before the pass). What
multi-pattern adds on top: each rule's own sample set is now `~p` times bigger (union across
patterns), and `match_rule_with_ratio`/`_own_ratio` try `~p` patterns per probe -- multiplying the
*existing* n^2 pass by roughly p^2, not p.

**Measured** (`rule_patterns.compile_rules`, synthetic rules matching the real `flight.lua`
grammar shape):

| rules | patterns/rule | wall time |
|---|---|---|
| 25 (today's real shipped count) | 1 | 9 ms |
| 25 | 3 | 70 ms |
| 100 | 1 | 108 ms |
| 100 | 2 | 444 ms |
| 100 | 3 | 1.02 s |
| 150 | 3 | 2.28 s |
| 200 | 3 | 4.09 s |
| 300 | 3 | 9.29 s |

Holding n=100 fixed, 1->2->3 patterns costs ~1x/4x/9x (p^2). Holding p=3 fixed, n=100->200 (2x)
costs ~4x, n=200->300 (1.5x) costs ~2.25x (both n^2). This compounds with the already-known
**5.0 s `AudioAdapterClient.put_rules` timeout** (`body-layer/src/belief/audio_client.py::
_DEFAULT_TIMEOUT_S`, the same timeout `[[bl17-stage3-4-cost-shape]]` flagged NOW for, now fixed at
the n-only growth rate) -- a timed-out push retries at the same cost with no backoff, silently
disabling the whole rule set for the sortie.

**Where the margin actually gets thin**: n=100,p=3 is ~1.0s (20% of the 5.0s budget, safe).
n=200,p=3 is ~4.09s (82% of budget) -- the same danger zone the prior regression was flagged NOW
for, now reachable at a rule count that looked "plenty of headroom" (118ms) under the n-only model
before multi-pattern existed. **If rule count or average patterns/rule is ever raised, re-run this
benchmark before assuming the old n-only numbers still bound it** -- they don't once p>1 is common.

Judged MONITOR, not NOW, here: today's real rule set is 25 rules, mostly single-pattern (one
two-pattern attempt, `level_off`/"level off", was tried and rejected by the collision check itself
-- see `plans/speech-rules/plan-multi-pattern.md`'s U25). Far below where this bites.

## What did NOT regress

`command_matcher._match_rules`/`match_rule_with_ratio` (the per-transcript hot path) scales n*p
instead of n, measured 1.32 ms/call at n=100,p=3 -- three to four orders of magnitude below
whisper's own transcription latency, same conclusion `[[bl17-stage3-4-cost-shape]]` already
reached for the n-only case. `rule_anchor_words`/`CachedRulePromptProvider` (D15's memoization)
are unchanged in shape by this stage -- still computed once per `RuleRegistry.swap`, not per
transcript, confirmed by reading `CachedRulePromptProvider.__call__`.

## Measurement technique note

No venv needed for `audio-adapter` benchmarks -- it is stdlib-only (`rule_patterns.py`,
`command_matcher.py` import nothing beyond stdlib + each other). `PYTHONPATH=src python3 -c
"import rule_patterns as rp; ..."` from inside `audio-adapter/` is enough; do not assume a missing
`.venv/bin/python` blocks a quick benchmark here the way it would for `body-layer` (lupa/pyproj/
numpy).
