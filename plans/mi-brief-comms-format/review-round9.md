# Review round 9 — `feature/mi-brief-comms-format`, commit 60d0a510

Scope: `git diff 9007d7b2..60d0a510 -- mission-interpreter` (40def2ab, e0485985: a stale
skip-guarded live-Ollama test brought in sync with `synthesize_mission_understanding`'s current
signature; 60d0a510: "call sign is the comms name; drop the model's meta notes" — the last
section of `docs/acceptance/2026-12-08-brief-comms-feedback.md`, "Call sign as the name,
2026-12-09").

## What changed

`src/schema/pilot_brief_page.py`:
- `_comms_name_side` now returns `(description, callsigns)` instead of folding a call sign into
  the name string in parentheses.
- `_split_comms_line`: when a call sign is present, `name` = the call sign(s); the description
  moves into `purpose`, merged with the model's own purpose text via the new `_what_for`/`_covers`
  pair (shorter wins when they say the same thing — stem-matched on 4+ letter prefixes — fuller
  wins when one adds to the other, both joined with `"; "` when they differ).
- `_MODEL_META_NOTE_RE` strips the model's own notes about what it omitted
  (`"(name only; channel omitted)"`, `"(purpose not stated in text)"`, etc.) from every line in
  `_string_list`, which feeds only `comms` and `ndbs` — not threat/support/friendly-operations.
- `_comms_purpose_side`: a leading `"purpose:"` label is dropped, and a purpose that is one single
  parenthesised span is unwrapped.

`src/synth/prompts.py`: the system prompt asks for a fixed comms-line shape
(`'<who> - call sign <X, if given> - <frequency> - <what for>'`) and a fixed NDB-line shape, and
tells the model to write no note about what it left out. The existing "never the radio name or
channel number" instruction is unchanged and still present.

## Verification performed

- `git rev-parse HEAD` matched the dispatched tip after `git merge --ff-only 60d0a510` (tree was
  already a clean ancestor).
- `ruff format --check`, `ruff check`, `mypy src` (strict, run from inside `mission-interpreter/`):
  all clean.
- Full test suite (`pytest -q -m "not slow"`, `.venv/bin/pytest` from the main checkout, since the
  worktree has no `.venv`): 395 passed, 5 skipped (one of the 5 is the live-Ollama test the two
  earlier commits touch — correctly still skip-guarded, not run here).
- **Replayed every stored reading** under `~/dcs-petrobrain-mission-readings/*/understanding.json`
  through `build_pilot_brief_json`, read-only, comparing `comms`/`navaids` between the pre-change
  revision (`9007d7b2`, loaded as a scratch module, deleted afterward — confirmed via
  `git status --porcelain`) and the current one. Diffs appeared in 7 of 17 missions. In every
  diffing case the call-sign-bearing lines now show the call sign as `name` and the description in
  `purpose`, merged with whatever purpose text existed; lines with no call sign are unaffected.
  Two real, previously-unseen defects (not covered by the existing test file) were confirmed fixed
  live: mission `37362d9f97ad…` had `"(name not given? frequency only; radio/channel numbers
  excluded)"` leaking into `purpose`; mission `95d9fb2a1df8…` had `"radio name/channel number not
  to be included)"` leaking into `purpose` on four of five lines. Both are now clean (`""` or the
  description, as appropriate). No case was found where the merge rule dropped a word that was not
  also present, filler aside, in the other side — i.e., no silent loss of distinguishing content.
- Checked the two user examples from the acceptance doc directly against the new unit test
  (`test_call_sign_is_the_name_and_meta_notes_dropped`): Volga → "middle-zone controller up to 75
  km from the airbase", Rubin → "ATC Kuznetsov aircraft carrier" — both match the user's stated
  preference exactly, including the "shorter wins when both say the same thing" rule derived from
  comparing the two examples.
- `_MODEL_META_NOTE_RE` checked for ReDoS: bounded `[^()]*` groups only, no nested unbounded
  quantifiers; a 20k-character adversarial parenthesis string substitutes in ~1ms.
- Checked the prompt change against the pre-existing "never the radio name or channel number"
  instruction: not contradicted, both still present in `_SYSTEM_PROMPT`.
- Checked `_MODEL_META_NOTE_RE`'s blast radius: `_string_list` (where it is applied) is called only
  from the `comms` and `ndbs` narrative fields, not from `mission_summary`/`threat`/`support`/
  `friendly_operations` — so a legitimate parenthetical elsewhere in the briefing cannot be
  stripped by this change.
- Comment-prune check: no durable (dated/quoted/measured) comment was deleted. One stale docstring
  found — see Required Fixes.

## Required Fixes

1. **`_split_comms_line`'s own docstring is stale about the exact behaviour this commit changed.**
   It still reads: *"...a bare band word dropped, the first piece the name and the rest -- e.g.
   'call sign Baikal' -- folded into it in parentheses."* That described the pre-commit behaviour
   (`_comms_name_side` folding the call sign into `name` in parens). The new behaviour, implemented
   a few lines below in the same function, is: when a call sign is present, the call sign alone
   becomes `name` and the description moves into `purpose` via `_what_for`. This is exactly the
   failure class this project has already caught once on this branch (round 6, "docstring cites
   nonexistent regex name") — a prose description not updated when the function it describes was
   restructured, in the single most load-bearing place for a wrong account to sit. Fix: rewrite the
   sentence to describe the call-sign branch (e.g. "...unless the line names a call sign, in which
   case the call sign alone becomes the name and the description is folded into 'What for'
   (`_what_for`) instead").

No other required fixes.

## Optional Refinements

- `_covers`'s stem match (`min(len(word), len(other)) >= 4 and (word.startswith(other) or
  other.startswith(word))`) is a prefix heuristic, not a real stemmer — pairs like `"cover"`/
  `"covert"` would match despite different meanings. Observed behaviour across all 17 replayed
  missions and the full test suite was correct; this is a latent looseness, not a demonstrated
  defect, and the worst case is dropping a word that turns out not to be truly redundant in a
  cosmetic "What for" label, not a safety-relevant value. Worth a narrower suffix allowlist
  (`-ed`, `-ing`, `-er`, `-or`) if a future reading surfaces a bad merge. (Optional.)

## Checklist notes

- No plan.md with `U<n>` ids exists for this feature (it has run as an iterative flight-feedback
  fix cycle against `implementation.md`/`docs/acceptance/...`, not an Architect plan) — nothing to
  ledger with `accepted-items-ledger.sh`.
- Not applicable here: tuning mechanism (mission-interpreter is outside `body-layer`, where the
  loader doesn't exist, and nothing here is a numeric behaviour constant); vocabulary/STT prompt
  coverage (no voice vocabulary touched); coordinate transforms; provenance/confidence fields (text
  formatting only, no DCS+GIS mixing); world-model data staging.
- Player-facing correctness: this is text-label correctness for a LAN brief page, not a DCS-control
  surface, so the "sane values, always" aircraft-control invariant does not apply; no omniscience
  leak introduced (all text still derived from the model's own narrative, nothing invented).

## Verdict

APPROVED WITH MINOR FIXES

## Review Confidence

Full read of the diff, plus live replay of every stored mission reading against both revisions of
the changed function (not just the diff or the implementer's own notes) and the full test suite.
