### Review Summary

Reviewed `feature/bl17-multi-pattern` (HEAD `9c941921`, base `be565839` = main) against
`plans/speech-rules/plan-multi-pattern.md` (D21-D25, U25) and root/`audio-adapter`/`body-layer`
`CLAUDE.md`. Video game add-on context noted: this is spoken-command grammar for a simulated
Mi-24P crew member in DCS World, not real hardware.

Scope matches the plan closely and the wire change (D25) was propagated to every producer and
consumer I could find by grepping, with one real exception (Required Fix 2). D21-D24's mechanics
(Lua-array coercion, per-rule pattern tuples, rule-level aggregation, the self-comparison guarantee)
are implemented as designed and match the architecture described. The gap is in test coverage: the
plan's own Stage 2/3 test-impact list named specific proofs that did not land, and the one proof
that did land (U25) surfaced a real pre-existing test-fixture drift that the task asked me to judge.

- D21 (`pattern | patterns` on `when.speech`): correct, arity unchanged, bad shapes degrade to
  `RuleLoadError`, covered by new loader tests including the empty-table/non-string-element cases.
  `_coerce_patterns`'s `isinstance(value, (bool, int, float)) or value is None` early return before
  `len()` is correct and avoids a wrong `TypeError`→crash on a scalar.
- D22 (highest ratio wins, tie breaks by declaration order, `s` filled from the winner only):
  implemented in `match_rule_with_ratio` as designed. **Not exercised by any test** — see Required
  Fix 1.
- D23 (rule×rule pass never compares a rule to itself, by construction): structurally true —
  confirmed `compile_rules`'s `for i, id_a ... for id_b in ids[i+1:]` only ever pairs distinct ids,
  so two patterns of one `CompiledRule` are never offered to `_rules_collide` against each other.
  **Also not exercised by any test** that builds a multi-pattern rule and runs it through
  `compile_rules` to show this — see Required Fix 1.
- D24 (`CompiledRule.patterns: tuple[CompiledPattern, ...]`, every rule-level function
  union/maxed across patterns): `first_literals`, `generate_samples`, `_perturbed_sample`,
  `rule_words`, `_own_ratio`, `_rules_collide`, `_collides_with_free_speech` all correctly widened.
  Matches the plan's description function-for-function. Minor plan/code signature drift, not a
  defect: the plan wrote `match_rule_with_ratio(...) -> tuple[..., int] | None` (a 4th element);
  the shipped signature is the 3-tuple `match_pattern_with_ratio` already returns, with no added
  index field. Harmless — nothing in the plan's own decisions depends on that 4th element existing
  — but worth a one-line note in the implementation log so a future reader doesn't wonder whether
  it was dropped by accident.
- D25 (wire: `patterns: list[str]`, not backward-compatible): confirmed on both ends —
  `audio_client.put_rules`, `body.py`'s two call sites, `server.py`'s `_handle_put_rules`
  (including new 400 cases for a missing/empty/non-string-element `patterns`), `check_rules.py`,
  `check_rule_patterns.py`. `RuleSet.ids_and_patterns` → `ids_and_pattern_lists`, `RawRegistration`,
  `CompiledLuaRule`, `_version_of` (separator `chr(0x1F)`, correctly distinct from the word-set
  grammar's own `|`) all moved together. One orphaned call site survived the rename —
  Required Fix 2.
- Whisper-prompt/vocabulary agreement (`CLAUDE.md`'s standing rule): this stage adds no new spoken
  token to `vocabulary.py`'s tables — `rule_words` already carries a rule's own words into the
  prompt via `extra_words`, and D24 correctly widens that path to union every pattern's words
  (checked `rule_words`'s diff directly). No `vocabulary.py`/`test_vocabulary.py` changes were
  needed or made.
- Tuning mechanism: plan states no new tuning constant; confirmed — nothing added touches
  Petrovich's behaviour (timing, thresholds); `_MAX_SAMPLES_PER_RULE`'s semantics changed (cap over
  the union, not per pattern) but it is a dry-run tool constant, not a `tuning.*` candidate.
- Comments: the pruned/rewritten docstrings keep every durable reference (D9, D13, E12, the
  2026-11-17 performance measurement, R1's lupa confirmation) — nothing load-bearing was dropped.
- `ruff format --check`, `ruff check`, `mypy --strict` (both subprojects, run from inside each):
  clean. `fast-tests.sh audio-adapter` (428 passed, 1 skipped) and `fast-tests.sh body-layer` (3074
  passed, 4 xfailed): clean. `tools/check_rules.py`, standalone and `--adapter-python` against the
  real audio-adapter venv: `ok: 3 rule file(s) checked`.

### Required Fixes

1. **The plan's own Stage 2/3 test-impact list for D22/D23 was not built.** `plan-multi-pattern.md`
   explicitly calls for: (a) a `match_rule_with_ratio` case where it "picks the higher-ratio pattern
   and falls back to declaration order on an exact tie"; (b) "a bad pattern at index 1 of a
   2-pattern rule rejects the whole rule with that pattern's own index named"; (c) "the two-pattern
   proof case ... run through `compile_rules` directly, confirming neither of a rule's own patterns
   disables the other, and that a genuine collision between one pattern of rule A and rule B's only
   pattern still disables both." None of these exist — `test_rule_patterns.py`'s only new
   multi-pattern cases are `generate_samples`' union (`test_unions_samples_across_several_patterns`)
   and `test_rules_api.py`'s bare acceptance check (`test_a_rule_with_several_patterns_is_accepted`,
   which asserts `200`/`accepted` but never gives the rule a second pattern that *would* collide
   with itself if `match_rule_with_ratio`'s tie-break or `compile_rules`'s self-comparison exclusion
   were wrong). This is the central behavioural guarantee of the whole stage — the thing D23's
   docstring and the README now both promise the rule author — and it currently has zero coverage
   that would fail if either guarantee broke. The implementation log's claim that "the mechanism
   ships proven ... by Stage 2/3's own unit tests" is not accurate for this specific guarantee.
   Add, in `audio-adapter/tests/test_rule_patterns.py`: a `CompiledRule` with two patterns that
   *would* match each other's own samples (so the test is a real proof, not a vacuous pass), run
   through `compile_rules` directly with no other rule present, asserting it is accepted; a
   two-pattern rule where pattern B scores higher than pattern A on some utterance and a case where
   two patterns tie, asserting declaration-order precedence via `match_rule_with_ratio`; a
   two-pattern rule with a bad pattern at index 1, asserting the rejection reason names "pattern 1";
   and one genuine cross-rule collision case where only one of rule A's several patterns collides
   with rule B's only pattern, confirming both still get disabled.

2. **`audio-adapter/tools/phrase_bench.py` is a broken call site this rename missed.** Line 18/27's
   documented dump command calls `rs.ids_and_patterns()`, which no longer exists on `RuleSet` (D25
   renamed it to `ids_and_pattern_lists()`) — running the documented command now raises
   `AttributeError`. Line 70's `compile_rules([(r[0], r[1]) for r in raw], ...)` also assumes the
   old `(id, pattern: str)` shape; even after fixing the dump command, `r[1]` would be a JSON list
   (`list[str]`) and needs `tuple(r[1])`, not a bare string, to match `compile_rules`'s new
   `list[tuple[str, tuple[str, ...]]]` signature. This tool is outside the mandated `ruff`/`mypy`/
   `pytest` set (same "checked individually" exemption `stt_bench.py` has per `audio-adapter/
   CLAUDE.md`), which is exactly why it wasn't caught by the checks that did run, and it is exactly
   the "grep every call site, not just the plan-named ones" hazard the implementer's own
   `.claude/agent-memory/implementer/feedback_grep_all_call_sites_not_just_plan_named_ones.md` flags
   from this same task. Fix both the docstring's dump command and the `compile_rules` call.

3. **`test_flight_rules_matching.py`'s `_FLIGHT_RULE_PATTERNS` fixture drift should be fixed on this
   branch, not left for later.** The implementer correctly flagged (implementation log, "Notable
   Discoveries") that the fixture's `level_flight` entry (`"level flight"`, a plain literal) and
   `level_off` entry (`"level off"`) have drifted from the real shipped `flight.lua`
   (`"level <form:flight|off>"` and `"stop turn"` respectively), and left it unfixed as
   pre-existing/out-of-scope. Asked to judge this directly: it should be fixed here. The drift is
   not a cosmetic staleness — it is specifically a *collision-hiding* drift, and this very stage's
   own U25 proof demonstrated the real collision the fixture would have missed (adding "level off"
   as a second `level_off` pattern collides with the real `level_flight` rule at ratio 1.0; the
   fixture's own `level_flight` entry, being a plain literal, never would have caught that, since it
   doesn't accept "level off" at all). `test_the_real_shipped_pattern_set_rejects_exactly_the_known_
   collisions` exists specifically to be "the kind of change that must be looked at, not silently
   absorbed" (its own docstring) — right now it is checking a stand-in file, not the real one, for
   exactly the two rules this stage's own work touched. Update the two fixture entries in
   `_FLIGHT_RULE_PATTERNS` to match the real `flight.lua` lines.

### Optional Refinements

- Note the `match_rule_with_ratio` plan/code signature drift (3-tuple vs. the plan's written
  4-tuple) in `implementation-multi-pattern.md` with one line, so a future reader checking the plan
  against the code doesn't have to re-derive that it was a deliberate simplification rather than an
  oversight. (optional — harmless either way, since nothing reads a 4th element)
- `_handle_put_rules`'s `assert isinstance(patterns_raw, list)  # patterns_valid narrowed it` is a
  runtime `assert` used purely for `mypy` narrowing in request-handling code. It's correct and
  harmless here (the preceding `if` already returns on the failing case, so the assert can never
  fire), but this project's dominant idiom elsewhere for the same situation is a `cast(...)` or
  restructuring the boolean check inline — worth matching if this pattern recurs, since `assert` in
  production code is occasionally stripped under `-O` (not a live risk today: nothing in this
  project's run-scripts passes `-O`, so this is a style note, not a correctness concern). (optional)

### Verdict

NEEDS REVISION

### Review Confidence

Full read of the diff (`git diff be565839..HEAD`), the plan, and the implementation log; ran both
subprojects' `ruff format --check`/`ruff check`/`mypy --strict`, `fast-tests.sh` for both, and
`check_rules.py` standalone plus `--adapter-python` against a real audio-adapter venv. Grepped the
whole tree (outside `.venv`/`tests`) for every `CompiledRule(`/`.elements`/`rule.pattern`/
`ids_and_patterns` call site to check the rename's completeness, which is how Required Fix 2 was
found. Did not re-run `tools/phrase_bench.py` itself (needs a whisper binary/model and a recorded
corpus neither available in this environment) — its brokenness was confirmed by reading, not by
executing it.

---

### Fix-round review

Reviewed `4f6a52f6` (diff `8abcb251..4f6a52f6`) against `implementation-multi-pattern.md`'s
"Review-fix round" log entry, which claims all three Required Fixes above are addressed.

- **Required Fix 1** — addressed, and the new tests are real proofs, not vacuous passes. Checked
  each one individually:
  - `TestMatchRuleWithRatio`: the higher-ratio-wins case uses a measured fuzzy ratio (0.875 mean)
    against an exact match (1.0) so the winner is forced by the scoring, not by iteration order;
    the two declaration-order tests use the *same* two patterns in opposite declared order and get
    the opposite slot result (`{"verb": "mark"}` vs `{}`), which is exactly the pair needed to rule
    out "later pattern always wins" as an alternative explanation — the review asked for this
    specifically and it is what landed.
  - `TestCompileRules`'s three additions: the self-collision-exclusion test uses two *identical*
    patterns on one rule with no other rule present — if `compile_rules` ever offered a rule
    against itself, this would score an exact tie and reject, so acceptance is a real proof of
    D23, not a tautology. The bad-pattern-at-index-1 test asserts `"pattern 1" in
    rejected[0].reason`, and `rule_patterns.py:1362` (`f"bad grammar in pattern {i}: {exc}"`)
    confirms that string is what the production code actually emits for that index, not what the
    test assumes it emits. The cross-rule collision test (`mark_here`'s second pattern "scan left"
    vs. `scan_left_other`'s only pattern "scan left") is an exact-ratio collision and asserts both
    ids end up in `rejected` — D23's other half.
  - Ran `test_rule_patterns.py` in isolation and confirmed all pass; mutation-checked by hand that
    `test_a_bad_pattern_at_index_1_...` would fail if the index in the rejection reason were wrong
    (reading the production f-string directly rather than trusting the test's own assumption).
- **Required Fix 2** — addressed. `phrase_bench.py`'s docstring now documents
  `ids_and_pattern_lists()` and the `compile_rules` call wraps `r[1]` in `tuple(...)`, matching
  `RuleSet`'s actual current method name and `compile_rules`'s `list[tuple[str, tuple[str,
  ...]]]` signature. Confirmed by `py_compile` and `--help`, both clean, in this review's own run
  (not re-trusting the log's claim).
- **Required Fix 3** — addressed, and correctly: diffed the new `_FLIGHT_RULE_PATTERNS` entries
  against the real `body-layer/config/rules/flight.lua` directly (`level_flight`'s pattern is
  literally `"level <form:flight|off>"` at line 67, `level_off`'s is literally `"stop turn"` at
  line 189) — the fixture now matches the shipped file exactly, not just more closely. The new
  `test_level_off_phrasing_resolves_to_level_flight_not_level_off` and the rewritten
  `test_level_off` together demonstrate the actual collision this stage introduced (U25) inside
  this test module, where it was previously hidden by the stale fixture — exactly what the review
  asked to see.
- The optional signature-drift note was also added to the implementation log, one line, as
  suggested (not required, just confirming it didn't get dropped).
- Re-ran everything the fix round claims: `ruff format --check`/`ruff check` clean in both
  subprojects (two pre-existing unformatted research `.md` files in `body-layer/research/`,
  `2026-10-05-security-audit.md` and `2026-11-17-lupa-sandbox.md`, flagged by `ruff format
  --check .` — confirmed via `git log` these are untouched by this branch, last touched by the
  Stage 0 lupa-spike commit `f1b1f7f4`, so pre-existing and out of this review's scope, not a new
  defect from the fix round); `mypy --strict src` clean in both; `fast-tests.sh audio-adapter`
  (435 passed, 1 skipped) and `fast-tests.sh body-layer` (3074 passed, 4 xfailed) clean;
  `tools/check_rules.py` standalone and `--adapter-python` against the real audio-adapter venv
  both `ok: 3 rule file(s) checked`.

No new Required Fixes from this round. No Optional Refinements beyond what is already on file
above.

### Verdict (fix round)

APPROVED

### Review Confidence (fix round)

Full read of the fix-round diff (`8abcb251..4f6a52f6`), re-ran the full check set named in the
task (format/lint/mypy/fast-tests for both subprojects, `check_rules.py`), and independently
verified each fix's claim against the actual production source (the rejection-reason f-string, the
real `flight.lua` lines, `RuleSet`'s current method name) rather than trusting the implementation
log's account.
