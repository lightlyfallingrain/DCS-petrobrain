# BL-B174 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume BL-B174`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b174-brain-template-pick` · worktree `../DCS-petrobrain-bl-b174` · base `main` at `907f1294`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done — goal CONCERNS settled by user answers; plan check ALIGNED; waiting on U1 + diagram review | alignment.md, plan.md |
| 2 Implement/Debug + review | not started | |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Record the user's U1 answer and any diagram comments in plan.md (`**Answered <date> (user,
verbatim):**`); amend + plan-check again if the comments change the plan. Then segment 2:
Implementer, plan Stage 1 (audio-adapter `template_pick.py`), Stage 2 (brain-layer, with the
real-model bench gate), Stage 3 (body-layer); Reviewer after.

## User decisions this session
- 2026-12-18 goal-check answers (alignment.md "User answers"): 1 verb-lost garbles act — *"yes"*;
  2 values only as heard — *"yes"*; 3 lone "you" — *"say again"*; 4 ~1.5 s — *"acceptable. It is
  much faster that a say-again loop anyhow."*

## Open questions for the user
- plan.md U1: legacy slotted commands out of step 4 for now (recommend yes).
- Diagram review artifact (throwaway): https://claude.ai/artifact/XvcZ4fziYfLFUsmzB9m8LX

## Things a resuming session would otherwise get wrong
- **Goal check Finding 1 was partly wrong and is corrected in alignment.md**: a non-wake-word miss
  gets "say again" deterministically (`_handle_unaddressed_miss`, brain-tool-calls U1), not BR-1's
  classify "confirm?". BL-B174 supersedes that U1 for clips carrying step-4 candidates — record
  "U1 REVISED for voice" in `plans/brain-tool-calls/plan.md` at DoD.
- Live brain runs `--decider ollama` (`run-scripts/run-brain.sh`); brain-layer has ONE job slot,
  a new job supersedes the old — plan D5 adds a separate slot for picks.
- `_handle_repair` keeps a hold on a garbled reply (asks again, then plain "say again" after
  `REPAIR_MAX_ASKS`) — step 4 never sees held replies; leave that.
- Step-3 data: `command_matcher.rank_sound_candidates` (66 phrase sound templates covering 44 of
  69 legacy tokens); rules (~33 in `body-layer/config/rules/*.lua`) via
  `rule_patterns.align_pattern(allow_missing=True)`.
- Wire validator trap: `body.py:_poll_transcripts` silently drops unexpected shapes (memory
  `project_bl17_stage4_wire_validator_drift_speed_target`) — test the new field through it.
- December speech logs: root `body-layer/logs/speech-202612*.jsonl` (git-ignored): 47 say_again,
  8 fallthrough, 843 act. The non-act transcripts are the stage-1 corpus.
- Latency: warm BR-1 classify ~130 ms, discriminate ~320 ms; cold ~2 s; `STAND_BY_AFTER_S` 2.0
  is for addressed turns only.
