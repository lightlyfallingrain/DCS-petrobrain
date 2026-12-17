# BL-B174 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume BL-B174`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b174-brain-template-pick` · worktree `../DCS-petrobrain-bl-b174` · base `main` at `907f1294`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done — U1 answered, diagrams approved | alignment.md, plan.md |
| 2 Implement/Debug + review | done — stages 1-3 built, stage 2 bench gate met, review APPROVED after one fix (self-review) | implementation.md, review.md |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
Segment 3: Performance Reviewer (`.claude/agents/performance-reviewer.md`) → `performance.md`,
then Security Mode 2 (`.claude/agents/security.md`) → `security.md`, over `git diff main` (tip
`8f601c2b`). Focus for perf: `template_pick.build_candidates` 2-62 ms per unplaced clip inside the
adapter's `/transcribe` handler; brain keep-alive memory. Focus for security: new wire fields
(`pick_candidates` body parse, brain `offered_lines`), the model reply → action seam.

## User decisions this session
- 2026-12-18 U1: *"leave out for now, note down in the conver-to-rule task to consider this item
  when implementing"* (noted in BL-17). Diagrams: *"diagram ok. Go ahead"*.
- 2026-12-18 goal-check answers (alignment.md "User answers"): 1 verb-lost garbles act — *"yes"*;
  2 values only as heard — *"yes"*; 3 lone "you" — *"say again"*; 4 ~1.5 s — *"acceptable. It is
  much faster that a say-again loop anyhow."*

## Open questions for the user
(none)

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
