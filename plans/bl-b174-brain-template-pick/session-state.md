# BL-B174 — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume BL-B174`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b174-brain-template-pick` · worktree `../DCS-petrobrain-bl-b174` · base `main` at `907f1294`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done — U1 answered, diagrams approved | alignment.md, plan.md |
| 2 Implement/Debug + review | done — stages 1-3 built, stage 2 bench gate met, review APPROVED after one fix (self-review) | implementation.md, review.md |
| 3 Perf + security | done — perf APPROVED-MONITOR, security APPROVED; user-directed D11 (take-off warm-up) built, reviewed, re-checked (self-review) | performance.md, security-review.md |
| 4 DoD + merge | not started | |

## Next action
Segment 4: DoD (`.claude/agents/dod.md`) → `dod-check.md`: `fast-tests.sh --full` in audio-adapter,
brain-layer, body-layer; checklist; notes harvest; BL-B174 done-entry with the "does this change
the next milestone" line (next is BL-B172); flight card naming `main`, `#needs-flight` (tell the
pilot a pick acts ~1 s after the clip — wait before repeating); delete this file; then `/merge`.
Optional: `pick_*` dispositions in sortie-log-triage.

## User decisions this session
- 2026-12-18 U1: *"leave out for now, note down in the conver-to-rule task to consider this item
  when implementing"* (noted in BL-17). Diagrams: *"diagram ok. Go ahead"*.
- 2026-12-18 goal-check answers (alignment.md "User answers"): 1 verb-lost garbles act — *"yes"*;
  2 values only as heard — *"yes"*; 3 lone "you" — *"say again"*; 4 ~1.5 s — *"acceptable. It is
  much faster that a say-again loop anyhow."*

- 2026-12-18 idea filed as [[BL-B176]] (deferred, conditional): *"give brain context of the few most
  recent commands ... Not to be done if current improvements already solve the problem."*

- 2026-12-18 D11: *"Typical Petrobrain use is cold start missions. MI runs on ground, when aircraft
  has not been started. Load small model on take off. MI is not needed after that. For air-start
  missions, no special rules."* Built in `015dfa7d`.

## Open questions for the user
- BR-1 decider's own startup warm-up (pre-existing, `brain-layer/src/brain_layer/__main__.py`
  `_build_decider`) still loads the small model at brain startup. Remove it too (recommended:
  only matters if the brain starts while MI runs), or keep? Asked 2026-12-18.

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
- Perf MONITOR items (performance.md): builder cost after the BL-17 port (linear in rules, 52→101 ms
  worst when doubled); `pick_timeout` rows after brain turns (Ollama `-np 1`). Ollama omitted
  `keep_alive` keeps the current expiry on the installed version (measured).
- Latency: warm BR-1 classify ~130 ms, discriminate ~320 ms; cold ~2 s; `STAND_BY_AFTER_S` 2.0
  is for addressed turns only.
