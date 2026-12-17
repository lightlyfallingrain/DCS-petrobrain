# BL-B171 short-command fuzzy matching — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b171-short-fuzzy`)

Invoked as `/non-agentic-workflow X-T32`: X-T32 is the priority list BL-B171 → BL-B174 → BL-B172;
this branch is its first open item. After this merges, the next item is `[[BL-B174]]`.

Branch: `feature/bl-b171-short-fuzzy` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b171-short-fuzzy` · tip: see `git log -1` (segment-1 commit on top of `83e7a8b5`) · base `main` at `f60100dd`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done; U1–U3 answered → Amendment 1, re-checked ALIGNED | alignment.md, plan.md (Amendment 1) |
| 2 Implement + review | done — APPROVED (self-review) | implementation.md, review.md |
| 3 Perf + security | done — perf APPROVED; security APPROVED after NFKC fix (re-reviewed) | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Segment 4 on the user's go: DoD role → `dod-check.md` (full suite both subprojects, checklist, notes
harvest, roadmap done-entry with next-milestone line, test card naming `main`), delete this file in
the DoD commit, then `/merge`. Command map: "them" is a new spoken word — check `/command-map`.

## User decisions this session
- U1 yes (act on closest hour) — but user hears "develop a clock" as twelve → consonant-skeleton hour guess.
- U2 "which one?" clarification, not confirm; "have controls" → plain say again.
- U3 all digits from BL-B166 digit logic, run before this stage; "fly heading seven zero" → "say again heading".
(Verbatim in plan.md Amendment 1.)
- 2026-12-17: "altitude one" (1 m) is valid, though rare — no backlog item.
- 2026-12-17: "you/I have controls is the only use of you/I in Petrobrain commands" → pronoun rule = the controls pair in practice.

## Open questions for the user
- None.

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
