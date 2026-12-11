# BL-17 — Multiple spoken patterns per rule: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; "rule," "pattern," "command" below are the spoken-command grammar for a simulated
Mi-24P crew member in the game, nothing touches real hardware.

Branch `feature/bl17-multi-pattern`, planned 2026-12-11 against tip `be565839` (= local `main`).
A sibling file to `plans/speech-rules/plan.md` rather than a new section there — that file is
already ~41K tokens and a further section would make it harder to read, not easier; this file's
decisions are numbered on from that plan's own `D`/`U` sequence (last used: `D20`/`U24`) so the
ledger script still finds them. `plans/speech-rules/plan.md` keeps a one-line pointer to this
file; `body-layer/ROADMAP/BL-17.md` gets a line naming this stage in progress.

### Goal

One rule may list several fixed spoken phrasings instead of exactly one — the user's own example:

```lua
when.speech("mark_here",
  { "mark here", "mark this position", "remember this location", "mark current position" },
  "always",
  function(s) ... end)
```

A plain string pattern keeps working unchanged. Two patterns belonging to *different* rules that
could both match the same wording still disable both (D9's clash rule, unchanged); two patterns
belonging to the *same* rule never disable each other, because the collision check never compares
a rule against itself.

### Prior work checked

`.claude/scripts/gq.sh "multiple spoken patterns for one rule"` and
`python3 .claude/scripts/memory-search.py multi pattern rule speech` — nothing proposes or decides
this already; both return `rule_patterns.py`'s existing single-pattern machinery (expected — this
*is* the mechanism being extended) and three general cautions worth carrying into this stage:
`project_lupa_sandbox_quirks_bl17_stage0` (a Python `TypeError` from a wrong-shape Lua argument
propagates unwrapped — the new pattern-list parsing must degrade to a `RuleLoadError`, never let a
bad call escape as a bare exception, same as D16's own `when.speech` arity handling already
does), `project_recurring_unguarded_nonfinite_float_before_conversion` (not applicable here — every
value this stage adds is a string, never a parsed number), and
`project_recurring_threadinghttpserver_shared_state_race` (not applicable either — `RuleRegistry.
swap`'s one-assignment discipline is unchanged by this stage, see D25 below).

### Investigator: not invoked

Nothing here depends on an unverified DCS-internals fact — no file format, coordinate system, or
scripting-API question. The one thing worth a quick confirmation is a `lupa` library-behaviour
detail (see Risk R1 below), which is a two-minute check against the pinned version, not a
reconnaissance task.

### Existing constants checked

No new timer, threshold, or bound. This stage adds no `tuning.*` declaration.

### Decisions (continuing `plans/speech-rules/plan.md`'s own D-numbering)

- **D21 — A rule's `pattern` argument becomes `pattern | patterns`: a Lua string (today's shape,
  unchanged) or a Lua array table of strings.** `when.speech`'s own arity stays 4
  (`id, pattern_or_patterns, category, handler`) — no fifth argument, no second entry point. A
  bad shape (an empty table, a table containing a non-string, a `nil`, a number) is a bad
  `when.speech` call: that one rule is disabled, the file is not (D6's existing finest-grain-honest
  posture, unchanged).
- **D22 — Which match wins when two of a rule's own patterns both match one utterance, and how
  `s` is filled.** Highest ratio wins; a tie between two patterns of the *same* rule breaks by
  declaration order (the earlier pattern in the Lua table) — never flagged `ambiguous`, because it
  is the same id and the same handler, so there is nothing for the pilot to disambiguate between.
  `s` is filled from the winning pattern's own slots only, never merged across patterns — two
  patterns of one rule may have different slots (or none), and merging would silently invent a
  value no pattern actually heard. Ambiguity across *different* rules (D13's `SEPARATION_MIN`
  tie-break) is unchanged — it already operates one level up, per rule, not per pattern.
- **D23 — The rule×rule collision pass never compares a rule against itself, by construction, not
  by a special-case check.** Audio-adapter's accepted-rule table is keyed by rule id, one
  `CompiledRule` per id holding a tuple of patterns (D24) — the pass already only iterates distinct
  ids (`compile_rules`'s existing `for i, id_a ... for id_b in ids[i+1:]`), so two patterns that
  belong to the same id are structurally never offered to `_rules_collide` against each other.
  This is what answers the goal's own "the clash check stays between different rules; one rule's
  own patterns may overlap each other without disabling it" — with no new branch, because the
  existing collision loop was already shaped this way once `CompiledRule` stopped being
  one-per-pattern.
- **D24 — `CompiledRule` holds a tuple of patterns, not one.** New type
  `CompiledPattern(pattern: str, elements: tuple[Element, ...])`; `CompiledRule.patterns:
  tuple[CompiledPattern, ...]` (at least one), `category` unchanged (still one per rule — a rule's
  patterns always share its category, there is no per-pattern category). Every function that used
  to read `rule.pattern`/`rule.elements` either becomes rule-level (unions/maxes across
  `rule.patterns`) or moves down to operate on one `CompiledPattern` at a time:
  - `rule.first_literal() -> str | None` becomes `rule.first_literals() -> frozenset[str]` (union
    over patterns) — `rule_anchor_words` widens `VERB_ANCHOR_WORDS` with *every* pattern's own
    first literal, not just one.
  - `generate_samples`/`_perturbed_sample`/`rule_words`/`_words_in` each run per-pattern and union
    the result across `rule.patterns` (the whisper-prompt bias (D10) must carry every pattern's
    own words, and the collision probes must be able to find a hit via any pattern).
  - `_own_ratio(rule, sample)` becomes the max of each pattern's own ratio against `sample` (`0.0`
    if none matches at all) — unchanged in spirit, just maxed across more than one elements tuple.
  - Matching gains one new rule-level function, `match_rule_with_ratio(rule, words)`, trying every
    pattern in `rule.patterns` (declaration order) and returning the best (D22); pattern-level
    `match_pattern`/`match_pattern_with_ratio` are unchanged, still the one place slot-parsing and
    fuzzy-literal scoring happen.
  - `command_matcher._match_rules` calls `match_rule_with_ratio(rule, words)` in place of today's
    direct `match_pattern_with_ratio(rule.elements, words)` — everything downstream of that call
    (the cross-rule `SEPARATION_MIN` tie-break, the `isinstance(value, (int, str, dict))` slot
    filter) is unchanged, since it already operates on one `MatchResult` per rule.
- **D25 — The wire (`PUT /rules`) carries `patterns: list[str]` per rule instead of `pattern:
  str`.** Deliberately *not* kept backward-compatible — this is a private wire between two
  processes this project owns on both ends, reloaded together (a `PUT` on every push, both sides
  on the same commit always), with no external consumer and no straddling-version window to
  protect (the same reasoning that let D16 add a required `category` field here with no
  versioning). `RuleRegistry.swap`'s one-assignment discipline (D8/D15) is unchanged — this stage
  changes what is inside the tuple being swapped, not how it is swapped, so the
  `ThreadingHTTPServer` concurrency guarantee that memory flagged as worth checking
  (`project_recurring_threadinghttpserver_shared_state_race`) already holds.

### Second-order effect

This is the mechanism BL-19 (Set Mark) needs — several near-synonymous mark phrasings sharing one
handler and one mission-memory write, instead of one rule per phrasing with hand-duplicated
bodies, or (the alternative the user flagged as the actual problem) one rule per phrasing
disabling each other at load time for "claiming the same wording" when they were never meant to
be different commands. It also quietly helps every future port of a command with more than one
natural phrasing (scan/report/watch), without needing a second mechanism each time. Nothing here
changes behaviour for a rule that keeps a single string pattern — every currently-shipped rule
except the Stage-5 proof below is untouched.

### Co-moving Fields

Not applicable — this stage adds no phase/mode state machine and no new `CrewConsole` field; it
is a grammar/matching/wire change with no runtime crew-state of its own.

### Implementation Plan

**Stage 1 (body-layer) — `when.speech` accepts `pattern | patterns`.**
- `src/rules/loader.py`: `RawRegistration.pattern: str` → `patterns: tuple[str, ...]`.
- `src/rules/engine.py`: new `_coerce_patterns(value: object) -> tuple[str, ...] | None` — `str` →
  one-element tuple; a Lua array table (detected by `len()`/`1..len` indexing, since it is neither
  `str`/`bool`/`int`/`float`/`None`) → every element must be a non-empty `str`, table must be
  non-empty, else `None`. `_build_when_table`'s `speech` closure calls this on the 2nd positional
  arg; `None` back is a `RuleLoadError` ("when.speech: pattern must be a string or a non-empty
  list of strings"), same as every other bad-shape branch already there. `CompiledLuaRule.pattern:
  str` → `patterns: tuple[str, ...]`. `RuleSet.ids_and_patterns() -> list[tuple[str, str, str]]`
  becomes `ids_and_pattern_lists() -> list[tuple[str, tuple[str, ...], str]]`; `_version_of` joins
  a rule's own patterns with a fixed separator inside its own line (order preserved, not
  re-sorted — declaration order is already deterministic) so the version hash stays stable run to
  run with no edit.
- `src/belief/audio_client.py`: `PUT /rules` body changes from `{"id", "pattern", "category"}` to
  `{"id", "patterns": [...], "category"}` per rule, reading `ids_and_pattern_lists()`.
- `src/body.py`: the two other `ids_and_patterns()` call sites (`--print-rules`'s loader-only
  push, and its own print loop) move to `ids_and_pattern_lists()`; the print loop joins a rule's
  patterns for display (e.g. `" | ".join(patterns)`).
- `tools/check_rules.py`: the subprocess payload to `check_rule_patterns.py` sends `"patterns"`
  (not `"pattern"`); the no-wording-check fallback's `"<" not in rule.pattern` becomes
  `not any("<" in p for p in rule.patterns)`.
- Tests: `tests/test_rules_loader.py`, the rule-engine test file covering `_build_when_table`,
  `tests/test_audio_client.py` (the `"pattern"` wire literal at line 236), any `--print-rules`
  test in `tests/test_body.py` — updated for the new shape, plus a new case: a rule declared with
  a Lua array of 2+ patterns loads as one rule with that many `patterns`, and each bad-shape case
  (empty table, non-string element, bare `nil`) is one `RuleLoadError`, not a crash.
- **Risk R1 (verify before relying on it)**: `_coerce_patterns`'s Lua-array detection assumes a
  lupa table supports Python `len()` and 1-based `tbl[i]` indexing the way `research/
  2026-11-17-lupa-sandbox.md` never had occasion to check (that note covers sandboxing, not table
  iteration shape). Confirm with a two-line REPL check against the pinned `lupa==2.8` before
  wiring `_coerce_patterns` on it; if the shape differs, append a dated addendum to that research
  note (this project's own convention for a DCS/library-internals finding) rather than guessing
  again later.

**Stage 2 (audio-adapter) — `CompiledRule`/`CompiledPattern`, rule-level aggregation.**
- `src/rule_patterns.py`: add `CompiledPattern`; change `CompiledRule.pattern`/`.elements` to
  `.patterns: tuple[CompiledPattern, ...]`; `first_literal()` → `first_literals() ->
  frozenset[str]`; `rule_anchor_words` unions over that; `_sample_elements`/`generate_samples`/
  `_sample_words_with_fuzzable_flags`/`_perturbed_sample`/`rule_words`/`_words_in` each become
  "per `CompiledPattern`, unioned over `rule.patterns`" (D24); new `match_rule_with_ratio(rule,
  words) -> tuple[dict[str, object], float, bool, int] | None` (D22); `_own_ratio` maxes over
  patterns.
- `compile_rules`'s parse step: `raw: list[tuple[str, tuple[str, ...]]]` now (id, patterns);
  parsing a rule's own pattern list with one bad pattern anywhere rejects the whole rule (same
  per-rule granularity D6 already uses — there is no "half a rule loaded" state), reported as
  `RuleRejection(rule_id, f"bad grammar in pattern {i}: {exc}")`.
- Tests: `tests/test_rule_patterns.py` — every existing single-pattern case still passes with
  `patterns=(CompiledPattern(...),)`; new cases: a two-pattern rule's `first_literals()`/
  `rule_words()`/`generate_samples()` union both patterns, `match_rule_with_ratio` picks the
  higher-ratio pattern and falls back to declaration order on an exact tie, and a bad pattern at
  index 1 of a 2-pattern rule rejects the whole rule with that pattern's own index named.

**Stage 3 (audio-adapter) — collision check over the aggregated per-rule samples.**
- `_rules_collide`/`_collides_with_legacy`/`_collides_with_free_speech` call `match_rule_with_ratio`
  (not the pattern-level function) against the *other* rule, and read `samples_by_id[rid]` as
  already being the union across that rule's own patterns (Stage 2 already made
  `_samples_with_perturbation` do this) — no further change needed to the collision loop structure
  itself; D23 (self-comparison never happens) already falls out of `accepted` staying one
  `CompiledRule` per id.
- Tests: `tests/test_rule_patterns.py` — the two-pattern proof case from Stage 5 (below) run
  through `compile_rules` directly, confirming neither of a rule's own patterns disables the
  other, and that a genuine collision between one pattern of rule A and rule B's only pattern
  still disables both (unchanged D9 behaviour, now reachable from either side of a multi-pattern
  rule).

**Stage 4 (wire + command matcher + tools).**
- `src/server.py`: `_handle_put_rules` reads `entry.get("patterns")` (a non-empty list of
  non-empty strings — malformed is the existing 400 shape, same message family as the
  `id`/`category` checks already there); `compile_rules` is called with `(id, tuple(patterns))`
  pairs.
- `src/command_matcher.py`: `_match_rules` calls `match_rule_with_ratio(rule, words)` in place of
  `match_pattern_with_ratio(rule.elements, words)` (D24's last bullet) — no other line in that
  function changes.
- `tools/check_rule_patterns.py`: `main()`'s `pairs` reads `item["patterns"]`; `_expand`/`_samples`
  iterate `rule.patterns`, unioning each pattern's own expansion, capped at the existing
  `_MAX_SAMPLES_PER_RULE` across the union (not per pattern — a rule with several patterns still
  gets at most that many dry-run samples total).
- Tests: `tests/test_rules_api.py` (`PUT /rules` body shape, malformed-`patterns` 400 cases),
  `tests/test_command_matcher_rules.py`, `tests/test_flight_rules_matching.py` (the real shipped
  `flight.lua` rule set — must still load and match identically once Stage 5's proof patterns
  land) — all updated for the new field name/shape.

**Stage 5 (docs + proof, no flight needed).**
- `body-layer/config/rules/README.md`: document `pattern | patterns` in "A rule"/"Pattern grammar",
  with the `mark_here`-style example from the goal, and the "same rule, multiple patterns never
  clash" rule from D23.
- **Proof, contingent on U25's answer**: add `"level off"` as a second pattern to the already-
  shipped `level_off` rule in `config/rules/flight.lua` (today: `"stop turn"` only) — the word the
  rule's own id already names, not offered as a spoken form until now (`"straight"` was dropped
  as a *different* command's synonym for this same concept, not this). Run
  `tools/check_rules.py` (standalone, then `--audio-adapter-url` against a live adapter) and
  record the real outcome — accepted (both patterns live) or rejected by the collision check
  (document which rule it collided with, keep `flight.lua` at its current single pattern, and the
  mechanism still ships proven by Stage 2/3's own unit tests regardless of this one example's
  fate).
- Update `body-layer/ROADMAP/BL-17.md` and `plans/speech-rules/plan.md`'s own pointer once this
  merges.

### Risks & Unknowns

- **R1** — the lupa table-detection assumption (Stage 1's own risk note above). Cheap to check,
  not yet checked.
- **R2** — a rule with many patterns multiplies `generate_samples`'/`_perturbed_sample`'s own
  output, which `compile_rules`'s rule×rule pass already runs at `O(n²)` over rules (D13's own
  performance fix reduced recomputation, not the pair count). No shipped rule is expected to carry
  more than a handful of patterns, so this is a MONITOR, not a blocker — flag for the performance
  pass if a later stage's rule count or per-rule pattern count grows materially past today's.
- **R3** — the whisper prompt (D10) grows by however many extra literal words a multi-pattern rule
  adds; the existing 224-token cap warning is unchanged and still the backstop, but a rule author
  adding several long alternative phrasings could push it sooner than one pattern per rule would
  have. Not measured here — same "measure before narrowing" posture D17 already established,
  revisit if the cap warning starts firing.

### Decisions Requiring User Input

- **U25: Use `level_off` ("stop turn" + new "level off") as this stage's own proof that an
  existing rule can safely gain a second pattern, or skip merging/extending any shipped rule and
  prove the mechanism via unit tests and a new throwaway test rule only?** Recommend: yes, add
  "level off" — it is the rule's own id already, low collision risk (nothing else in the shipped
  set uses either of those two words as its own first literal), and reversible: if the load-time
  collision check rejects it, `flight.lua` reverts to its current single pattern with no cost
  beyond a recorded finding.

  **Answered 2026-12-11 (coordinator, verbatim): "Add 'level off' (Recommended)": add "level off"
  as a second pattern to the `level_off` rule in `body-layer/config/rules/flight.lua`, and write
  the README docs as the plan says. Run `tools/check_rules.py` and record the real outcome. If
  the collision check rejects it, keep `flight.lua` at a single pattern and record which rule it
  collided with, as the plan says.**

  **Outcome: rejected, as this entry's own risk assessment did not anticipate.** The low-
  collision-risk reasoning above checked `level_off`'s own first literal ("stop"/"level") against
  every *other* rule's first literal, but missed that `level_flight`'s pattern is
  `"level <form:flight|off>"` (`config/rules/flight.lua`) — a word-set, not a plain literal, whose
  own second alternative *is* the literal word "off." `level_off`'s trial second pattern, "level
  off," therefore matches `level_flight`'s own pattern at ratio `1.0` (literal "level" exact, the
  word-set resolving "off" exactly) — an exact tie with `level_off`'s own clean sample, which
  `_is_genuine_collision` correctly calls a genuine collision (U10's "two rules claiming the same
  wording"), not a near-miss. `tools/check_rules.py --adapter-python <audio-adapter venv>`
  reported both `level_flight` and `level_off` rejected with "collides with another rule, an
  existing command, or free speech." `flight.lua` is reverted to `level_off`'s original single
  pattern ("stop turn"), with the finding recorded as a comment on that rule. The mechanism itself
  ships proven regardless, by Stage 2/3's own unit tests (`test_rule_patterns.py`'s multi-pattern
  cases) and the `mark_here`-style example in the README — this was one example's own fate, not a
  defect in the collision check.
