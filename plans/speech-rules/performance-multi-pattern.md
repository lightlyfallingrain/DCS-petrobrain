### Performance Review

Video game add-on context: audio-adapter/body-layer recognise and dispatch spoken commands for a
simulated Mi-24P crew member in DCS World; nothing here touches real hardware.

Batch: BL-17 multi-pattern Stages 1-5 + review-fix round · `be565839..4f6a52f6`
(fast-forwarded onto the expected tip from `worktree-agent-ad16fcafac41f3a1e`'s prior HEAD
`be565839`).

### Scope

Multiple spoken patterns per rule (D21-D25): `CompiledRule.patterns: tuple[CompiledPattern, ...]`
replaces one pattern per rule; every rule-level function (`generate_samples`, `_perturbed_sample`,
`rule_words`, `first_literals`, `_own_ratio`, the collision checks) now unions/maxes across a
rule's own patterns; new `match_rule_with_ratio` tries each pattern and keeps the best. Two hot
paths matter here, per the task: `command_matcher._match_rules`/`match_rule_with_ratio` (per
transcript — voice latency) and `rule_patterns.compile_rules` (per `PUT /rules` — mission restart
and poll-retry-on-mismatch).

### Findings

#### `compile_rules`'s O(n²) rule×rule collision pass — cost now also scales with patterns²

- **Location:** `audio-adapter/src/rule_patterns.py::compile_rules`, `_rules_collide`,
  `_samples_with_perturbation`.
- **Risk:** This pass was already `O(n²)` over rule count (a prior, already-fixed regression is
  recorded in `.claude/agent-memory/performance-reviewer/project_bl17_stage3_4_cost_shape.md` —
  the 66-107x per-pair-recompute bug, fixed by precomputing `samples_by_id` once per rule before
  the `C(n,2)` pass). D24 widens each rule's own sample set to the union across its patterns, and
  `match_rule_with_ratio`/`_own_ratio` now try every pattern per probe — both multiply the
  *existing* `O(n²)` pass by roughly `p²` on top (measured below), not just `p`. The concrete
  external failure mode this feeds is already documented: `AudioAdapterClient.put_rules` times out
  at **5.0 s** (`body-layer/src/belief/audio_client.py::_DEFAULT_TIMEOUT_S`), and a timed-out push
  retries at the *same* cost with no backoff — a push that fails once at a given scale is sticky,
  silently disabling the whole rule set for the sortie.

  **Measured** (`audio-adapter/src/rule_patterns.py`, plain stdlib Python 3.15, no venv needed —
  this subproject is stdlib-only; synthetic rules, same shape as the real `flight.lua` grammar):

  | rules | patterns/rule | `compile_rules` wall time |
  |---|---|---|
  | 25 (today's real count, mostly 1 pattern) | 1 | 9 ms |
  | 25 | 3 | 70 ms |
  | 100 | 1 | 108 ms |
  | 100 | 2 | 444 ms |
  | **100 (task's own "realistic" scale)** | **3** | **1.02 s** |
  | 150 | 3 | 2.28 s |
  | 200 | 3 | 4.09 s |
  | 300 | 3 | 9.29 s |

  Confirms roughly `O(n² · p²)`: holding `n=100` fixed, 1→2→3 patterns/rule costs ~0.11/0.44/1.02 s
  (≈1×/4×/9×, i.e. `p²`); holding `p=3` fixed, `n=100→200` (2×) costs ~4×, `n=200→300` (1.5×) costs
  ~2.25×, both consistent with `n²`.

  **Today's real rule set (25 rules, 24 single-pattern + one two-pattern attempt that was
  rejected and reverted) is nowhere near this** — 9 ms, trivial. The task's own "~100 rules × 3
  patterns" scenario lands at ~1.0 s, comfortably under the 5.0 s timeout (~20% of budget). The
  reason this is still worth recording rather than waved through: the combined `n²·p²` growth means
  the *margin* to that timeout shrinks fast past this point — `n=200, p=3` already consumes ~82% of
  the 5.0 s budget, the same danger zone the prior (now-fixed) regression was flagged NOW for. A
  rule-count or average-pattern-count increase that looked safe under the old `O(n²)`-only model
  (e.g. "200 rules was 118 ms before, plenty of headroom") is not safe once multi-pattern rules are
  common at that count.

- **Action:** MONITOR, not NOW. No shipped rule exceeds a couple of patterns and the shipped
  count (25) is far below where this bites. The plan's own R2 made the same call; this review adds
  the concrete numbers so the next scale decision has a real threshold instead of "a handful of
  patterns is probably fine."
- **Mitigation (for when MONITOR is revisited):** the collision pass's dominant cost is
  `difflib.SequenceMatcher.ratio()` calls inside `_best_probe_word`/`match_pattern_with_ratio`,
  now called once per (sample × other rule's patterns) instead of once per sample. If rule count or
  average patterns/rule grows materially past this stage's own numbers, the cheapest fix (same
  shape as the prior one) is a further precomputation: cache each rule's own `_own_ratio` per
  sample (it is a pure function of the rule and its own generated samples, independent of which
  other rule is being probed) instead of recomputing it inside every pair's `_rules_collide` call —
  today it is already memoized *across rules* (`samples_by_id`) but not *across pairs for the same
  rule's own ratio*. A harder ceiling (skip free-speech/legacy-probe-style early exits, cap
  patterns/rule, or move the pass off the request thread into a background compile with the old
  rules still live) would be an architectural change and should go to the Architect if the shipped
  rule count ever approaches the 150-200 range.

#### `command_matcher._match_rules` / `match_rule_with_ratio` — per-transcript hot path

- **Location:** `audio-adapter/src/command_matcher.py::_match_rules`,
  `rule_patterns.match_rule_with_ratio`.
- **Risk:** Each transcript now tries every active rule's *every* pattern (previously one pattern
  per rule), so this path scales with `n · p` instead of `n`. Measured directly: at 100 rules × 3
  patterns, `_match_rules` costs **1.32 ms/call**. Whisper transcription itself (the step
  immediately before this on the same request) runs in the hundreds of milliseconds to low seconds
  — three to four orders of magnitude slower. No per-request heap allocation pattern changed from
  before this stage: `_match_rules` already built one `matches` list per call; it is now doing more
  comparisons inside the same loop shape, not allocating differently.
- **Action:** APPROVED, no action. Negligible against the voice-latency budget by a wide margin,
  consistent with the prior cost-shape memory's finding that a rule hit (~1-2 ms order) was already
  3+ orders of magnitude below whisper's own latency before this stage, and multi-pattern's `×p`
  multiplier (small — "a handful" per the plan) does not change that conclusion.

#### Whisper prompt growth (R3) and `rule_anchor_words`/`CachedRulePromptProvider`

- **Location:** `rule_patterns.rule_words`, `rule_anchor_words`, `CachedRulePromptProvider`.
- **Risk:** D24 widens `rule_words`/`first_literals` to union every pattern's own words, so a
  multi-pattern rule contributes more words to the whisper prompt bias than a single-pattern one
  would. Both are still computed once per `RuleRegistry.swap` (D15's existing memoization,
  unchanged by this stage — confirmed by reading `CachedRulePromptProvider.__call__`, which only
  rebuilds on a `version` change), not per transcript, so this is a precomputed cost, already off
  the hot path. The actual exposure is the 224-token whisper prompt cap (`vocabulary.py`), which
  a wordier multi-pattern rule set could reach sooner — this is the plan's own R3, unmeasured by
  design ("same measure-before-narrowing posture D17 already established").
- **Action:** MONITOR (plan's own call, unchanged by this review — no new information makes it
  more urgent; today's 25-rule set is far from the cap).

### Verdict

APPROVED — MONITOR
