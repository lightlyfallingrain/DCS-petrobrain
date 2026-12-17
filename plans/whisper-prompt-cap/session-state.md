# whisper-prompt-cap (BL-B130) — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume whisper-prompt-cap`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `fix/whisper-prompt-cap` · worktree `../DCS-petrobrain-whisper-prompt-cap` · base `main` at `8261d03b`

Sequence: bug fix → Debugger → Reviewer → Security → DoD. Goal/plan aligners skipped: no new
behaviour, it restores bias whisper was meant to have.

| Segment | State | Outputs |
|---|---|---|
| 1 Investigation | done | measurement + bench in `debug.md` |
| 2 Debug + review | done — APPROVED (self-review) | `debug.md` (c70b9107), `review.md` (940eafc4) |
| 3 Perf + security | done — perf APPROVED; security found a quadratic trim on large `PUT /rules`, fixed + re-reviewed | performance.md, security-review.md, review.md (re-review) — 84320d7c |
| 4 DoD + merge | not started | dod-check.md |

Segments 1 and 2 ran without a stop between them (the bug-fix segment 1 was investigation only;
the main loop carried straight on — noted to the user).

## Next action
Segment 4: DoD (`.claude/agents/dod.md`) → `dod-check.md`: `fast-tests.sh --full` for
audio-adapter and body-layer, checklist, notes harvest, BL-B130 entry done + `#needs-flight` with
the "does this change the next milestone" line (yes: BL-B171 is re-sized by the flight), test card
naming `main`; delete this file in the DoD commit; then `/merge`.

## User decisions this session
- U1 (2026-12-17) — *"fix BL-B130, recommendation above approved"*. The recommendation: the
  guard counts real whisper tokens, not words, and warns loudly; the prompt is made to fit by
  letting the IRSA alphabet go first and keeping command words.

## Open questions for the user
- None blocking. Flight owed after merge (`#needs-flight`): scan commands in the cockpit.

## Things a resuming session would otherwise get wrong
- Prior bench (`audio-adapter/research/2026-11-18-state-hint-bench.md`): reordering *within* the cap
  bought nothing. This fix is about what falls *off* past the cap — a different question.
- Bench result (252 clips, small.en): over-cap prompt 236 ok / 10 wrong / 6 miss; fitted
  240 / 9 / 3. Corpus is only in the root checkout (`audio-adapter/data/corpus/`, ignored).
- whisper.cpp's tokenizer = GPT-2 regex pre-split + greedy longest match (from its source, read
  from memory; not vendored). 4-token headroom (`PROMPT_TOKEN_BUDGET` 220).
- Shipped rules after the fix: 219 tokens, left out foxtrot juliett november romeo sierra yankee.
