# BL-B166 — Definition of Done

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow`. **Verdict scoped to tip
`6ef7565d`** (plus this report's own commit).

## Mechanical checks
| Check | Result |
|---|---|
| Subprojects touched (from the diff) | `audio-adapter`, `body-layer` (+ `plans/`, `docs/`, `notes/`, `.claude/agent-memory/`, roadmaps) |
| audio-adapter ruff format/check, mypy --strict | pass |
| audio-adapter **full** suite (`fast-tests.sh --full`) | 795 passed, 2 skipped — at `6ef7565d` |
| body-layer ruff format/check, mypy --strict | pass |
| body-layer **full** suite (`fast-tests.sh --full`) | 4496 passed, 4 xfailed — at `38443d2c`; body-layer **code** unchanged since (only `ROADMAP/` files differ, `git diff --stat 38443d2c..6ef7565d -- body-layer`) |
| Rule files (`tools/check_rules.py`) | "ok: 6 rule file(s) checked" |
| Debug output / TODO / breakpoint in the diff | none |
| Working tree | clean before this commit |

## Criteria
- Implementation matches `plan.md` incl. Amendments 1 REVISED and 2 — yes (`implementation.md`).
- Unplanned scope — the pre-existing digit→IRSA-letter fuzz fix (Stage 1) and the DoD tie-break
  fix; both stated in `implementation.md`, both serve E4.
- Reviewer findings — all addressed (`review.md` rounds 1–4, APPROVED; self-review).
- Performance — APPROVED, MONITOR continuation cost vs holdable rules (`performance.md`).
- Security — APPROVED; L1 accepted by the user (`security-review.md`).
- Tests meaningful, none broken; two existing tests pinning the old wire/signature were kept
  unchanged by sending the new fields only when present.
- Tunables: `REPAIR_HOLD_S`, `REPAIR_HEARD_BUFFER_S`, `REPAIR_MAX_ASKS` via `tuning.*`; rendered
  `defaults.toml` read; adapter-side constants are literals, flagged.

## Accepted decisions (`accepted-items-ledger.sh`)
| U | Status |
|---|---|
| U1 | built — Stage 1 `likely_match` (`e946dfa3`), Amendment 1 REVISED resolver (`6b074b25`); tests `test_likely_template.py`, `test_digit_sound_alikes.py` |
| U2 | built — `REPAIR_MAX_ASKS` = 2 (`99e58b8b`); `test_unrecognised_reply_reasks_then_gives_up` |
| U3 | built — `is_holdable` / `HOLDABLE_MIN_VALUES` (`e946dfa3`); `TestHoldable`, non-mark `orbit_point` |
| U4 | built — bare cancel / disregard / never mind drop only the hold (`99e58b8b`); `test_bare_cancel_drops_only_the_hold`, `test_disregard_drops_only_the_hold` |

## Acceptance boundary — what fixtures cannot reach
- **Whisper's real output.** Every test feeds text; whether whisper actually writes "tree", "won",
  "leema", "x ray" (or something else entirely) is only known from a sortie's speech log.
- **The window as the pilot feels it.** `busy_until_sim` is an estimate (`SPEECH_RATE_WPS`
  uncalibrated); whether 10 s + 1.5 s after the *estimated* end of the ask is enough is a cockpit
  judgement.
- **Ask wording heard by ear** ("Mark snail charlie uniform, say again rest.") — clear or too long
  only when spoken by the TTS voice over rotor noise.
- **Whether a mark lands where the pilot meant** — the merge is tested; the map position needs the
  kneeboard/F10.

## Acceptance
**PENDING (live)** — card https://claude.ai/artifact/6mTSp2DKgmmUdrE9RyQtYE (source
`docs/acceptance/2026-12-17-bl-b166-card.md`), branch `main`; `#needs-flight` on `BL-B166`. The
card's phrases were run through the real matcher and the shipped rules before publishing — that
run found the "turn heading banana" tie (fixed, `6ef7565d`).

## Knowledge harvest
`notes/voice-recognition-and-command-matching.md`: sound-not-spelling for closed value sets;
stateless matcher / stateful dialogue; gate before every write. Memories: reviewer (gate every
branch), implementer (word-set floor too loose for values), performance-reviewer (matcher cost vs
STT), dod (run the card's phrases through the real rules).

## Roadmap
`body-layer/ROADMAP/BL-B166.md` `[x]` `#status/done #needs-flight` with done-entry and the
next-milestone line; backlog index updated; root `ROADMAP.md` body-layer row updated (last done
BL-B166, next BL-B168 per the user).

## Verdict
**DoD PASSED** → `/merge`.
