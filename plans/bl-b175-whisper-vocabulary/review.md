# BL-B175 — review (Stages 1–3)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review.** Performed by the main loop in the Reviewer role (non-agentic mode), the same
session that wrote the code. Read from `git diff main...HEAD` and the plan as written, not from
memory, and checked by mutation where the role asks for it. There was no independent read.

### Review Summary

Scope matches plan Stages 1–3 (Stage 4 waits on U1). Checks:

- **E1–E10 traced** (alignment.md plan check): tiers never reorder the prompt; handover is
  modeless; digits are always in; `worst_overflow` is judged over every mode combination at push,
  so a handover never speaks an error; only the `ics` channel is accepted; pass 2 is used only on a
  complete same-rule match.
- **Co-moving fields** (plan table): the provider cache is keyed by `(version, modes)`. The engine
  override bypasses the provider (test: the provider is not called), so `fitter.last` describes
  pass 1. Clip `prompt_*` is read before pass 1. `/transcribe` snapshots `rules`/`anchor_words`
  once and uses them for both passes.
- **Accepted items ledger:** U1 is deferred to Stage 4 (implementation.md); U2 and U3 are recorded,
  with U3 = keep the tiered prompt and `[[AA-B9]]` filed.
- **Mutations:**
  - `CATEGORY_MODE`: setting `flight_handover` → flying, or dropping `flight_control_any`, each
    turns a test red.
  - `active_modes` seat branch disabled: red.
  - `plan_second_pass` forced to always fire: 12 of 21 red.
  - All restored by checksum.
- **No new float parsed from outside** (`modes`, `mode` and `channel` are strings; `channel` is
  compared against a tuple, so an unhashable value is safe).
- **Vocabulary/prompt agreement:** no command word was added. The first pass drops only the IRSA
  set, by plan, and letters get pass 2.
- **No tuning constants.** audio-adapter has no loader. `_DIGIT_WORDS` in `second_pass.py` is a
  vocabulary list, not a behaviour constant.
- **Existing tests changed:** only where the wire changed (listed in implementation.md).

### Required Fixes

- ~~The targeted digit prompt lacked "niner"~~: the first pass primes "niner" by user direction
  (2026-12-17), so a radio-style "niner" in pass 2 was unprimed. **Fixed** in this round
  (`second_pass._DIGIT_WORDS`, test asserts it). Re-checked: second-pass tests pass, ruff and mypy
  clean.

### Optional Refinements

- `speed_target`'s own value words ("max", "maximum") are not in the targeted prompt. The Stage 3
  bench's only two firings were "speed max" clips, and pass 2 could not help them (research note).
  Cheap to add per slot type if letters and numbers prove worth it in flight. Not blocking.
- `server._parse_modes`'s `unknown_seen` set keeps each unknown mode name a LAN peer sends, with no
  cap. Handing this to the Security pass rather than deciding it here.
- T1 decodes every letter command twice (about +0.9 s at p90). The user accepted this; the
  performance pass looks at two whisper processes at once.

### Verdict
APPROVED (after the one fix above)

### Review Confidence
Full read of the merge-base diff of `src/` in both subprojects, and of the new and changed tests.
This is self-review (see top).
