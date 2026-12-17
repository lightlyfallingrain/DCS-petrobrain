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
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

Segments 1 and 2 ran without a stop between them (the bug-fix segment 1 was investigation only;
the main loop carried straight on — noted to the user).

## Next action
Segment 3: Performance Reviewer (`.claude/agents/performance-reviewer.md`) → `performance.md`;
Security Mode 2 (`.claude/agents/security.md`) → `security.md`. Surfaces to look at: the ggml
reader (reads a local file named on the command line; sizes validated), the fit loop (runs once
per `PUT /rules`, ≤26 removals × a count over ~1.2 kB), `PUT /rules` response field parsed in
body-layer (capped: 200 words × 40 chars).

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
