# BL-B171 short-command fuzzy matching — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b171-short-fuzzy`)

Invoked as `/non-agentic-workflow X-T32`: X-T32 is the priority list BL-B171 → BL-B174 → BL-B172;
this branch is its first open item. After this merges, the next item is `[[BL-B174]]`.

Branch: `feature/bl-b171-short-fuzzy` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b171-short-fuzzy` · tip: see `git log -1` (segment-1 commit on top of `83e7a8b5`) · base `main` at `f60100dd`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, awaiting user U1–U3 | alignment.md (goal CONCERNS → settled by plan; plan ALIGNED), plan.md |
| 2 Implement + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Record the user's U1–U3 answers in `plan.md` ("Answered <date> (user, verbatim):"), then segment 2:
Implementer, Stage 1 ("mark them") of `plan.md`.

## User decisions this session
- (pending) U1 act on closest-sounding hour; U2 keep confirm for different-command ties; U3 bearing phrases out of the sound pass.

## Open questions for the user
- U1–U3 in `plan.md`.

## Things a resuming session would otherwise get wrong
- **Corpus for Stage 3's gate**: every `disposition in (say_again, fallthrough, repair_ask_short)`
  transcript across `body-layer/logs/speech-*.jsonl` in the **repo root** (logs are git-ignored, so
  not in the worktree): 107 distinct. Regenerate rather than trusting a copy.
- Scratch probes (not committed) loaded the shipped rules by regex over `body-layer/config/rules/*.lua`
  (`when.speech("<id>", "<pattern>" | {…})`) into `rule_patterns.CompiledRule` directly — bypasses
  collision checks, fine for measurement.
- Whole-utterance sound key (no anchor) was tried and **rejected**: "fly heading seven zero" → scan
  bearing 270, "you can" → full scan. The anchor rule (≥ 1 non-number word equal or sound-equal)
  is what makes Stage 3 safe.
- "clock" (heard, after "a" is stripped as filler) vs "o'clock" (phrase word) never compare equal —
  the sound-equal anchor (key ratio ≥ 0.8) is needed for the worked case.
- `_phrase_match_ratio`'s `_PHRASE_WORDS` keeps apostrophes ("o'clock"); heard words do not.
