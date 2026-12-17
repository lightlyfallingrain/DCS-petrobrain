# whisper-prompt-cap (BL-B130) — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume whisper-prompt-cap`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `fix/whisper-prompt-cap` · worktree `../DCS-petrobrain-whisper-prompt-cap` · base `main` at `8261d03b`

Sequence: bug fix → Debugger → Reviewer → Security → DoD (no behavioural goal content beyond
recognition; goal/plan aligners skipped — it restores bias whisper was meant to have).

| Segment | State | Outputs |
|---|---|---|
| 1 Investigation | in progress | measurement in `docs/acceptance/2026-12-17-sortie-feedback.md` ("BL-B130 measured"); bench pending |
| 2 Debug + review | not started | debug.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Read the bench result (scratchpad `prompt_bench.py`, over-cap vs fitted prompt on
`audio-adapter/data/corpus/raw`, 252 clips — corpus lives only in the root checkout, git-ignored),
record it in `debug.md`, then implement the fix below.

## User decisions this session
- U1 (2026-12-17) — approved the main loop's recommendation: *"fix BL-B130, recommendation above
  approved"*. The recommendation: the guard counts real whisper tokens, not words, and warns
  loudly; the prompt is made to fit by letting the IRSA alphabet go first and keeping command words.

## Fix shape (main loop's, from U1)
1. `audio-adapter`: count prompt tokens exactly the way whisper.cpp does — GPT-2 regex pre-split,
   then greedy longest match against the vocabulary read from the ggml model file given by
   `--whisper-model`. (whisper.cpp's `tokenize()` is greedy longest-match, not BPE merges, so this
   is exact, not an approximation.)
2. Fit: if over 224, remove IRSA words from the prompt, most tokens first, until it fits. If still
   over: warn loudly, naming the words whisper will drop.
3. Loud: the overflow (if any remains) is reported in the `PUT /rules` response; body-layer prints
   a banner and speaks the existing system-error line (`action_file_error_pending`).

## Things a resuming session would otherwise get wrong
- Prior bench (`audio-adapter/research/2026-11-18-state-hint-bench.md`): reordering *within* the cap
  bought nothing. This fix is about what falls *off* past the cap — a different question.
- The adapter's old guard counted words (cap 200); prompt was 197 words, ~236 tokens: silent.
- Corpus is in the root checkout only (`audio-adapter/data/corpus/`, ignored); run benches there,
  read-only.
