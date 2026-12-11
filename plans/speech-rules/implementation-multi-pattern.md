### Implementation Summary

Built `plans/speech-rules/plan-multi-pattern.md` Stages 1-5 in full (U25 was answered mid-task by
the coordinator, bringing Stage 5 into scope). `when.speech`'s second argument now accepts either
a Lua string (unchanged) or a non-empty array table of strings; `CompiledRule` on the audio-adapter
side carries a tuple of `CompiledPattern`s instead of one `(pattern, elements)` pair, and every
rule-level function (`generate_samples`, `_perturbed_sample`, `rule_words`, `first_literals`,
`_own_ratio`) runs per-pattern and unions across a rule's own patterns. The wire (`PUT /rules`,
`check_rule_patterns.py`) carries `patterns: list[str]`, not kept backward-compatible with the old
`pattern` field, per D25.

**R1 (lupa array-table check), done first as the plan asked**: confirmed directly against the
pinned `lupa==2.8` — a Lua table literal supports Python `len()` and 1-based `tbl[i]` indexing
exactly as `_coerce_patterns` assumes (`len({"a","b","c"}) == 3`, `tbl[1] == "a"`). No addendum to
`research/2026-11-17-lupa-sandbox.md` was needed since the shape matched. One edge case the test
suite deliberately does not cover: a trailing `nil` hole (`{"ok", nil}`) collapses to a length-1
table under Lua's own `#`-operator semantics (measured, not assumed), so `_coerce_patterns` sees
one valid pattern rather than a bad shape — documented in the test that would otherwise have
wrongly expected a rejection.

**U25 outcome (Stage 5 proof)**: adding "level off" as a second pattern to the shipped `level_off`
rule collided exactly with the existing `level_flight` rule's own `"level <form:flight|off>"`
word-set (both resolve "level off" at ratio 1.0 — a genuine exact-tie collision, not a near-miss).
`tools/check_rules.py` confirmed the rejection; `flight.lua` is reverted to `level_off`'s original
single pattern ("stop turn"), with the finding recorded as a Lua comment on that rule and verbatim
in the plan's own U25 entry. The mechanism ships proven regardless, by Stage 2/3's unit tests and
the `mark_here`-style README example.

### Files Changed

**body-layer (Stage 1):**
- `src/rules/loader.py` — `RawRegistration.pattern: str` → `patterns: tuple[str, ...]`.
- `src/rules/engine.py` — `CompiledLuaRule.pattern` → `patterns`; new `_coerce_patterns` (Lua
  string or non-empty array table → tuple, `None` on any other shape); `_build_when_table`'s
  `speech` closure routes through it; `RuleSet.ids_and_patterns` renamed `ids_and_pattern_lists`
  (returns `(id, patterns, category)` triples); `_version_of` joins a rule's own patterns with
  `chr(0x1F)` inside its own line (not `"\n"` and not a plain `"|"`, which a word-set pattern's own
  grammar already uses).
- `src/belief/audio_client.py` — `put_rules` takes `list[tuple[str, tuple[str, ...], str]]`; wire
  body sends `"patterns": [...]` per rule.
- `src/body.py` — `_push_rules` and `--print-rules`'s both call sites updated to
  `ids_and_pattern_lists()`; the print loop joins a rule's patterns with `" | "`.
- `tools/check_rules.py` — the subprocess payload to `check_rule_patterns.py` sends `"patterns"`;
  the no-wording-check fallback checks every pattern for a slot marker, not just one.
- `config/rules/flight.lua`, `config/rules/README.md` — Stage 5 (see above).

**audio-adapter (Stages 2-4):**
- `src/rule_patterns.py` — new `CompiledPattern` (pattern string + parsed elements);
  `CompiledRule.patterns: tuple[CompiledPattern, ...]` replaces `pattern`/`elements`;
  `first_literal()` → `first_literals() -> frozenset[str]`; new `match_rule_with_ratio(rule, words)`
  (tries every pattern in declaration order, highest ratio wins, ties break by declaration order);
  `generate_samples`/`_perturbed_sample`/`rule_words`/`_own_ratio` each run per-pattern and union;
  `compile_rules` takes `list[tuple[str, tuple[str, ...]]]`, rejects a whole rule on the first bad
  pattern in its own list (reporting which index); `_rules_collide`/`_collides_with_free_speech`
  updated to try every pattern/use the rule-level matcher.
- `src/command_matcher.py` — `_match_rules` calls `match_rule_with_ratio` in place of
  `match_pattern_with_ratio(rule.elements, ...)`.
- `src/server.py` — `_handle_put_rules` reads `entry["patterns"]` (non-empty list of non-empty
  strings; the old `pattern` field alone is a 400 — D25, deliberately not backward-compatible).
- `tools/check_rule_patterns.py` — `main()`/`_samples` read/iterate `patterns`; `_MAX_SAMPLES_PER_
  RULE` is now a cap across the union of a rule's own patterns, not per pattern.

**Tests updated for the new shape** (every one the plan named, plus one it did not):
- `body-layer/tests/test_rules_loader.py`, `test_rules_engine.py` (new multi-pattern + bad-shape
  cases), `test_audio_client.py` (new multi-pattern `put_rules` test).
- `audio-adapter/tests/test_rule_patterns.py` (new `_rule` helper + `test_unions_samples_across_
  several_patterns`), `test_command_matcher_rules.py`, `test_flight_rules_matching.py`,
  `test_rules_api.py` (new multi-pattern-accepted + three malformed-`patterns` 400 cases).
- `audio-adapter/tests/test_command_matcher.py` — **not named by the plan's test-impact list**: it
  has its own `_rule()` helper (`TestHvrtBareWordShortcut`) building `CompiledRule` directly, same
  shape as the two named files, and broke the same way. Fixed.

### Notable Discoveries

- **`test_flight_rules_matching.py`'s own `_FLIGHT_RULE_PATTERNS` fixture had already drifted from
  the real shipped `config/rules/flight.lua`, independently of this stage** — `level_flight`'s
  fixture entry is the plain literal `"level flight"`, but the real rule is the word-set
  `"level <form:flight|off>"`; `level_off`'s fixture entry is `"level off"`, but the real rule is
  `"stop turn"`. Verified empirically: pushed the fixture's own `level_flight`/`level_off` pair
  through the real `compile_rules` and got zero collisions, which only holds because the fixture's
  `level_flight` never actually accepts "level off" — the real one does, which is exactly what
  Stage 5's own proof (above) hit. Left unfixed (out of this stage's scope, and the module's own
  docstring already carries the "keep in sync by hand" warning), flagged here per the hand-off
  convention.
- **A phantom-vs-missing test asymmetry, found while enumerating call sites**: the plan named
  `test_command_matcher_rules.py` and `test_flight_rules_matching.py` as needing updates for their
  `_rule()` helpers; `test_command_matcher.py` has an identical, independently-written helper the
  plan never mentioned. Caught by grepping every `CompiledRule(` call site in the suite rather than
  trusting the plan's own list.

### Checks

(body-layer/, audio-adapter/)

- `ruff format --check`: pass (both)
- `ruff check`: pass (both)
- `cd <subproject> && .venv/bin/mypy src`: pass (both, strict, 0 errors)
- Tests: audio-adapter full suite 575 passed, 2 skipped; body-layer full suite collects cleanly
  (smoke), targeted rule-matching selection 183 passed; `tools/check_rules.py` (standalone +
  against a real audio-adapter subprocess) reports 0 problems on all 3 shipped rule files.

### Review-fix round (`plans/speech-rules/review-multi-pattern.md`, 2026-12-11)

**Required Fix 1** — the plan's own named D22/D23 proofs for `match_rule_with_ratio`/
`compile_rules`'s self-comparison exclusion did not exist. Added to
`audio-adapter/tests/test_rule_patterns.py`: a `TestMatchRuleWithRatio` class (highest-ratio
pattern wins regardless of declaration order; an exact tie breaks by declaration order, proven
both ways by swapping which pattern is declared first so the result cannot be "the later pattern
always wins" in disguise) and three `TestCompileRules` additions — a rule with two *identical*
patterns accepted with no other rule present (a real proof D23 holds: two identical patterns
would score an exact-tie collision if the pass ever compared the rule to itself), a bad pattern
at index 1 rejecting the whole rule with "pattern 1" named, and a multi-pattern rule where only
one of its patterns collides with a different rule's only pattern, disabling both.

**Required Fix 2** — `audio-adapter/tools/phrase_bench.py`'s documented dump command and
`compile_rules` call both still assumed the pre-D25 `(id, pattern: str)` shape. Fixed: the dump
command now calls `rs.ids_and_pattern_lists()`, and the `compile_rules` call wraps each rule's
JSON pattern list with `tuple(r[1])` instead of passing `r[1]` bare. Confirmed by `py_compile`
and `--help` (no whisper binary/corpus available here to run it end to end, same limitation the
review itself noted).

**Required Fix 3** — `test_flight_rules_matching.py`'s `_FLIGHT_RULE_PATTERNS` fixture had
drifted from the real `config/rules/flight.lua`: `level_flight`'s entry was the plain literal
`"level flight"` (real: the word-set `"level <form:flight|off>"`) and `level_off`'s was
`"level off"` (real: `"stop turn"`). Fixed by hand-copying the real strings, rather than making
the fixture read the Lua file directly — this module's own docstring already documents the
hand-sync convention (matching `test_command_matcher_rules.py`'s `_TURN_RULE`), and parsing
`flight.lua` reliably from `audio-adapter` without `lupa` (a body-layer-only dependency, module
independence) would mean writing a second, fragile Lua-pattern extractor just for this, for a net
decrease in how obviously-correct the fixture is. **Correcting it surfaced the real collision
U25's Stage 5 proof already found**: once `level_flight`'s fixture entry is the real word-set, the
real collision shows up inside this module too, not only in the standalone `check_rules.py` run.
`TestPlainPhrases.test_level_off` now asserts "stop turn" → `level_off` (not "level off", which no
longer matches it at all); `TestLevelFlight` gained
`test_level_off_phrasing_resolves_to_level_flight_not_level_off`, asserting "level off" resolves
to `level_flight` with `slots == {"form": "off"}` — the fixture now shows the true collision
truthfully instead of hiding it.

**Optional (signature-drift note)**: `match_rule_with_ratio`'s shipped return type is the 3-tuple
`match_pattern_with_ratio` already returns (`tuple[dict[str, object], float, bool] | None`), not
the 4-tuple with a trailing `int` the plan's own Stage 2 text wrote
(`tuple[..., int] | None`). Deliberate simplification, not a dropped field — nothing in any of
D21-D25's decisions reads a 4th element, and `_rule_patterns.py`'s own docstring on the function
already documents the real 3-tuple shape.

**Checks after the fix** (both subprojects, worktree lacked `.venv` — symlinked to the main
checkout's real venvs, each still the subproject's own pinned interpreter): `ruff format --check`
pass, `ruff check` pass, `mypy --strict src` pass (both, 0 errors); audio-adapter full suite 582
passed/2 skipped; body-layer full suite 3074 passed/4 xfailed; `fast-tests.sh` for both pass;
`tools/check_rules.py` standalone and `--adapter-python` against the real audio-adapter venv both
report `ok: 3 rule file(s) checked`; `phrase_bench.py` compiles and `--help` runs cleanly.
