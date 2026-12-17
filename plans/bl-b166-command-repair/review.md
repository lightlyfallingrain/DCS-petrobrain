# BL-B166 — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

**Self-review.** Performed inline by the main loop under `/non-agentic-workflow`, from
`git diff main...feature/bl-b166-command-repair` and `plan.md` as written on disk, checklist item by
item — weaker than an independent read; the author has just understood this code.

## Round 1 — 2026-12-17, tip `a0142385`

### Review Summary

Stages 0–3 match the plan and Amendment 1 REVISED. Adapter stateless, dialogue state in
body-layer, values strict throughout; every accepted `U<n>` built (`accepted-items-ledger.sh`: U1–U4
each name the code and test). Four required fixes, all small.

Checklist: mypy/ruff clean in both subprojects; fast sets pass (adapter 765, body-layer 3326);
boundary floats — `continuations[].ratio` checked with `math.isfinite` and 0..1, NaN/±inf tested;
tuning — three body-layer constants via `tuning.*`, rendered `defaults.toml` read: first sentences
say what each does, the buffer's coupling to `SPEECH_RATE_WPS` is in its rendered sentence (an
earlier draft had the direction backwards; fixed before this round); adapter constants are `Final`
literals and flagged (no loader there); vocabulary/prompt — no new command words; "hundred"/
"thousand" stay out of the whisper prompt per the existing documented decision
(`rule_patterns.rule_words` docstring: whisper writes numerals — "altitude 2,500" → 2500 checked);
new files staged; no debug output.

### Required Fixes

1. **A low-confidence reply that completes the held command drops the hold.** `_apply_merge` runs
   `classify_response`; below `CONFIRM_FLOOR` (0.30) the disposition is `say_again`, and the hold
   was already cleared — "Say again?" and everything kept is gone. Contradicts E8 (a reply that is
   itself not trusted keeps what is held and asks again). Fix: on a `say_again` disposition keep
   the hold and re-ask (counted against `REPAIR_MAX_ASKS`).
2. **A durable measurement was pruned.** The `_DIGIT_WORD_HOMOPHONES` comment lost *"altitude 3
   **to** 0 radar" -> 320* and the ×3 count on "heading to seven zero". Restore verbatim (in
   `vocabulary.DIGIT_SOUND_ALIKES`, where the table now lives).
3. **A superseded decision was deleted, not marked.** `_consume_number_word_phrase` lost
   *"'thousand' composition is out of scope this stage (D14)"*. Restore with a superseded marker
   pointing at BL-B166 (`docs/PROCESS.md`, "Superseding a decision").
4. **Co-moving row untested**: "merge completes into confirm band → `_pending_confirmation` set with
   the *merged* slots, `_pending_repair is None`". Add the test.

### Optional Refinements

- IRSA word-sets still fuzz at the shared 0.5 floor on the exact path ("bearing" ~ "tango" 0.5);
  repairs use 0.75 and a digit can no longer become a letter. Worth a backlog item, not this one.
- "Copy." on disregard is a wording choice the user did not make — mention it at the boundary.

### Verdict

CHANGES REQUESTED — 4 required fixes.

## Round 2 — 2026-12-17, tip `5efdf4bc`

Self-review of the fix diff (`a0142385..5efdf4bc`). Fixes 2–4 verified: the measurement and the
D14 sentence restored verbatim (D14 marked superseded); the confirm-band test asserts the merged
slots and the cleared hold.

**Fix 1 was incomplete** (required, applied in round 2): the faint-reply check sat after the
"still missing" branch, so a faint reply that filled *part* of a held command was still stored.
Moved to the top of `_apply_merge` (`confidence < CONFIRM_FLOOR` → nothing kept, re-ask, counted);
test `test_faint_partial_reply_fills_nothing`. Re-checked: ruff/mypy clean, body-layer fast set
3329 passed.

### Verdict

APPROVED (after the round-2 fix) — self-review; segment 3 (performance, security) is the next
independent-ish read.

## Round 3 — Amendment 2, 2026-12-17, tip `31dbd6d5`

Self-review of `ebc0716f..31dbd6d5`. Matches Amendment 2 as written: IRSA only (directive sets
keep `_resolve_word_set` and its near-tie guard; IRSA gets the 0.2 sound-key lead instead); the
measured "bearing"/"tango" path now rejects on both the exact and the repair path (tested); a
two-word form advances the word index by two in both matchers (`i += consumed`, `walk(e + 1, i +
consumed)`); the digit guard and `stop` hold; no new spoken vocabulary (IRSA words already reach
the prompt via `rule_words`). The aligner's value guard now also protects sound-alike letters.
Checks: ruff/mypy clean, adapter suite 794 passed.

### Verdict

APPROVED — self-review.

## Round 4 — DoD-found tie-break fix, 2026-12-17

Self-review of the one-function change in `partial_match`: the tie rule and the sort use the same
`heard()` measure, so a genuine tie ("set mark banana", both set-mark forms) is still no partial
(re-checked against the shipped rules); the measure only adds kept values, never fixed-word
misses (partials allow none). Adapter suite 795 passed. **APPROVED.**
