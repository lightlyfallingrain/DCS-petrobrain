# DoD Check — BL-B171 short-command fuzzy matching

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

DoD role performed inline by the main loop (`/non-agentic-workflow`). Branch
`feature/bl-b171-short-fuzzy`, `main` merged in (`0e16be3d`, clip log BL-B175 D — auto-merged,
no conflict).

## Verdict: PASSED — acceptance PENDING (live, `#needs-flight`)

| Check | Result |
|---|---|
| audio-adapter format/lint/mypy | pass (merged tree `0e16be3d`) |
| audio-adapter **full** suite | 898 passed, 2 skipped (merged tree `0e16be3d`) |
| body-layer format/lint/mypy | pass |
| body-layer **full** suite | 4576 passed, 4 xfailed (`e72d9606`; main's merge touched no body-layer code) |
| Debug output | branch adds 0 `print(`; the script's count is pre-existing (`main` has 20 in audio-adapter) |
| TODO/FIXME, error suppression, untracked files, memory paths | pass (`/dod-check`) |
| Review | APPROVED, incl. re-review of the security fix (`review.md`, self-review) |
| Performance | APPROVED (`performance.md`) |
| Security | APPROVED after the NFKC fix (`security-review.md`) |
| Scope | plan + Amendment 1; six departures recorded with their measurements (`implementation.md`) |

## Accepted decisions
- **U1** act on closest hour — built (`_resolve_hour`, `test_and_develop_a_clock_scans_twelve`).
- **U2** "which one?", I/you → say again — built (`voice_clarify`, `test_voice_clarify.py`).
- **U3** digits from BL-B166 logic first — built (no number scored by sound; bearing tokens out;
  rule partial stops the sound pass; `test_incomplete_heading_is_say_again_heading`).

## Acceptance boundary — what fixtures cannot reach
- Whether whisper produces these garbles in flight, and whether the guesses are the ones the pilot
  meant: tests use logged transcripts, not audio. The floors (0.6 short rules, 0.6 sound, 0.1 hour
  margin) rest on one season of logs and one positive sound case.
- How "Scanning twelve o'clock" lands when it is the wrong hour — whether a guess is easier to
  correct than a say-again is the pilot's judgement.
- The "which one?" question has no shipped trigger yet.

Card: `docs/acceptance/2026-12-17-bl-b171-card.md` (published as an artifact after merge), branch
`main`. Commands to start the services are the user's usual ones — **UNVERIFIED** live here.

## Harvest
- `notes/voice-recognition-and-command-matching.md`: three bullets (sound key vs the ear; anchored
  sound matching; `isdigit`/`int` Unicode).
- Agent memory: goal-aligner (hour-by-ear), security (Unicode digits).
- Recurring-fix check: the one fix (Unicode digits) is a first instance; related to the NaN/Infinity
  boundary memory, a different mechanism. No pattern memory needed.

## Next milestone
`[[BL-B174]]` next per X-T32; narrower now — `rank_sound_candidates` is the step-3 data it filters
templates with. Roadmap done-entry on `body-layer/ROADMAP/BL-B171.md`; root row and X-T32 updated.
