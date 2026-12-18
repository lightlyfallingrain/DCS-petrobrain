# BL-B174 — Definition of Done

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

DoD role performed by the main loop under `/non-agentic-workflow` (self-check). **Verdict scoped to
tip `2f5f6095`** (code); the commit carrying this report adds only docs (this file, roadmap, notes,
card) and deletes `session-state.md`.

## Checks (subprojects from `git diff --name-only main`: audio-adapter, brain-layer, body-layer)

| Subproject | ruff format | ruff check | mypy --strict | full suite (`fast-tests.sh --full`) |
|---|---|---|---|---|
| audio-adapter | pass | pass | pass | 924 passed, 2 skipped |
| brain-layer | pass | pass | pass | 129 passed |
| body-layer | pass | pass | pass | 4611 passed, 4 xfailed |

## Checklist

- Implemented as planned: D1–D10 plus D11 (take-off warm-up, user direction 2026-12-18) and the two
  named additions in `implementation.md` (opening word-set lines; client pick slot). PASS
- No unplanned scope added silently. PASS
- Invariants: values only as heard (C2) — the model selects an offered line, never writes a value;
  code owns the token and slots. PASS
- Debug output / TODOs in added source: none (prints only in `brain-layer/tools/template_pick_bench.py`,
  a bench tool). PASS
- Tests meaningful: absence tests mutation-checked (handover exclusion, own slot, supersede,
  client slot, confidence floor, take-off warm-up). PASS
- Reviewer: `review.md` APPROVED, one required fix applied; D11 change reviewed APPROVED. PASS
- Performance: `performance.md` APPROVED — MONITOR. Security: `security-review.md` APPROVED
  (re-checked after D11). PASS
- Accepted decisions ledger: **U1** (legacy slotted commands out of step 4) — **built as decided**:
  no candidates for them (`audio-adapter/tests/test_template_pick.py`), porting note in
  `body-layer/ROADMAP/BL-17.md`. PASS
- Working tree clean after this commit. PASS

## Acceptance boundary — what the fixtures cannot reach

- **What the pilot hears and when**: the ~1 s act / ~2 s "say again" timing through the real
  1 s body tick, ICS release and TTS — only a flight shows whether it feels like an answer or a lag.
- **Whisper's real garbles**: the candidate builder was measured on 55 logged December clips; new
  garbles may lose words the builder has no line for.
- **Model judgement on live clips**: the bench showed sensible picks on the logged misses and that
  the model seldom says NONE; whether wrong picks are rare enough is the flight's question
  (`[[BL-B176]]` waits on it).
- **Take-off warm-up in a real mission**: verified with brain + Ollama on this Mac (`POST /warm_up`
  → 202, model expiry +60 min); the take-off edge itself is fixture-tested only.

## Acceptance

PENDING (live). Card: https://claude.ai/artifact/GeBCRRsQax7DqH9Xxf9QCX (source
`docs/acceptance/2026-12-18-bl-b174-card.md`), fly `main`. Entry `body-layer/ROADMAP/BL-B174.md`
tagged `#needs-flight`; it batches with the BL-B171 card on one sortie.

## Knowledge harvest

- `notes/model-selection-and-local-llm-serving-brain-layer-br-1.md` — Ollama residency measured
  (keep-alive is not a pin; omitted keep-alive keeps expiry; num_ctx consistency); load in-flight
  model at take-off.
- `notes/voice-recognition-and-command-matching.md` — model copies a line, never writes one;
  garbles lose the opening command word.
- Recurring-fix check: the one required fix (new voice route skipped `CONFIRM_FLOOR`) is a first
  occurrence (reviewer memory `feedback_new_voice_path_honours_confirm_floor`); no pattern memory.

## Verdict

**PASSED** — merge with `/merge`.
