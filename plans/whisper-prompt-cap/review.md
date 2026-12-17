### Review Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review** (main loop performing Reviewer under `/non-agentic-workflow`, no independent
read). Mitigation: reviewed from the committed diff `main..c70b9107` and `debug.md`, checklist
walked item by item, and the three load-bearing behaviours mutation-checked.

Scope: BL-B130 bug fix — `audio-adapter` prompt fitting (`whisper_prompt.py`, `vocabulary.
to_prompt(omit=)`, `__main__` wiring, `PUT /rules` `prompt_truncated`) and the body-layer loud
path (`PutRulesResult.prompt_truncated`, `_push_rules` banner + `action_file_error_pending`,
`--print-rules`). No plan file (bug fix); the user decision is U1 in `session-state.md`, and it is
built: tokens counted for real, loud on overflow, IRSA alphabet goes first.

Checklist:
- **Player-facing correctness**: the shipped rules now give a 219-token prompt with the framing and
  every command word present; six IRSA words left out. Snail-grid letters are read by sound
  (`[[BL-B166]]`), so their lost bias is the cheaper loss — user's call (U1). Benched, `debug.md`.
- **Outside-process floats**: none parsed. The ggml reader validates magic, sizes and lengths and
  raises `WhisperModelError` on a short or foreign file; tested.
- **Types**: mypy --strict clean in both subprojects.
- **Tuning mechanism**: `PROMPT_TOKEN_BUDGET` lives in audio-adapter, where the loader does not
  exist; it shapes recognition, not what Petrovich does. Ordinary constant, per root `CLAUDE.md`.
- **Vocabulary ↔ STT prompt**: no word added or renamed. `test_vocabulary.py`'s coverage test is
  over `to_prompt()` without `omit`, so it still holds every table word; runtime omission of IRSA
  words is the deliberate, user-decided exception and is logged at INFO each time.
- **Comments pruned**: the removed `_WHISPER_PROMPT_WORD_CAP` block's only durable line (~135
  tokens for the shipped vocabulary) is still in `vocabulary.to_prompt`'s docstring. The stale
  "server.py's own 224-token-cap warning" line in `CachedRulePromptProvider` was rewritten.
- **Mutation**: dropping `action_file_error_pending = True` → `test_push_rules_prompt_budget`
  red; answering `prompt_truncated: []` unconditionally → `test_rules_api` red; removing the
  most-tokens-first sort → `test_whisper_prompt` red. All restored.

### Required Fixes
None.

### Optional Refinements
- Done in review: `_read` typed `BinaryIO` (was `object` + `type: ignore`); the module docstring's
  "is its actual algorithm" now says where that comes from (whisper.cpp source read from memory,
  not vendored) and what agrees with it (the bench) — a claim about external code should carry its
  source.
- Not done: a cheap empirical cross-check of the token count against whisper-cli itself would
  close the remaining "from memory" gap. The 4-token headroom covers a small difference.

### Verdict
APPROVED

### Review Confidence
Full read of the diff (14 files, ~600 lines incl. tests). Self-review — see summary.

---

### Security fix re-review (segment 3)

Change: `_front_words_over` linear scan → binary search, plus
`test_a_huge_rule_push_is_trimmed_in_logarithmic_counts` (`security-review.md`).

- **Correct?** The predicate "tail from `k` fits the budget" is monotone in `k` (removing more
  words never adds tokens: the pre-split makes each word's tokens independent of its neighbours,
  apart from the joining space each carries). Search over `[1, len]` returns the smallest `k` that
  fits, or `len` (all words) when none does — the linear scan's own fallback. Checked equal to the
  linear scan on 300- and 1 000-word pushes against the real model.
- **Test shows the red**: reverting to the linear scan fails it (3 s, thousands of counts);
  the fix passes in 0.03 s.
- **Player-facing**: none — the shipped rules never reach this path (219 tokens, nothing truncated).
- Checks: ruff/mypy clean, `test_whisper_prompt.py` 11 passed.

Verdict: APPROVED.
