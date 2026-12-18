## Security Deep Analysis: BL-B175 whisper vocabulary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Batch: Stages 1–3 · base `1727a265` .. `2721fd7a` (merge-base diff, `git diff main...HEAD`)

**Self-review**: the main loop performing the Security role, Mode 2 (non-agentic mode). There was
no independent read. The diff came first, then a pattern scan over its added lines (eval/exec,
subprocess, shell, open/paths, pickle, `loads`, `int(`/`float(`).

### Dependency Status
No dependency change.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/stt_engine.py` `transcribe` | `command += ["--prompt", prompt]` (subprocess argv) | Pass 2's prompt is the framing sentence plus words from rules pushed over `PUT /rules`, the same origin as the first-pass prompt since `[[BL-17]]` D10. It is passed as one argv element with no shell, and starts with the fixed framing text, so it can never be read as a flag. **False positive.** | none |
| `audio-adapter/src/server.py` `_parse_modes` / `unknown_modes_seen` | unbounded set fed by the request | Every distinct unknown `modes` name a peer puts on `GET /transcripts/poll` is stored forever and logged once. A LAN scanner looping over random names grows memory and the log without bound (each request ≤ the HTTP line limit, ~64 KB). Wedging takes a long time; nothing crashes. **Low risk**; see the matrix below. | user decision |
| `audio-adapter/src/server.py` `/transcribe` `channel` | request value echoed in a 400 | `repr()` of the value inside a JSON error, bounded by the existing body-size guard, never used in a path or command. Not a finding. | none |
| `audio-adapter/src/server.py` `PUT /rules` `mode` | closed-set check | Anything outside `KNOWN_MODES` (non-strings included) → 400 before use. Not a finding. | none |
| `audio-adapter/src/server.py` `_second_pass` | second whisper process per request | A peer posting clips that trigger T1 doubles the whisper CPU per request. `/transcribe` already spawns one decode per request, so this is the existing class, at most ×2, not a new one. Not filed. | none |
| `body-layer/src/belief/audio_client.py` `get_transcripts` | URL built from modes | `urlencode` of an internally produced set. Not a finding. | none |

No new float or int is parsed from the wire (`math.isfinite` rule not engaged). No new file path is
built from received data: the clip log's `second_pass` row is JSON inside the existing row, in the
existing per-run directory. Prompt injection: the pass-2 transcript reaches body-layer and the brain
by exactly the path the pass-1 transcript did. No new channel.

**Finding:** the unknown-mode set and its log lines grow without bound.
**Location:** `audio-adapter/src/server.py`, `_parse_modes` and `unknown_modes_seen`.
**Probability:** low. It needs a LAN host deliberately sending many distinct mode names. Default
bind is loopback.
**Impact:** low. Memory and log growth over a long run; no crash, no code execution.
**Recommended action:** (C) fix now. Cap the set (e.g. 32 names); past the cap, drop unknown
names without storing or logging them. About 3 lines plus a test.

Options:
  (A) Ignore — documented acceptance of this risk
  (B) Backlog it — file an `AA-B` entry, fix later
  (C) Fix now — Implementer → Reviewer, then this check again
  (D) Stop

### Verdict
APPROVED, pending the user's choice on the one low-risk finding (non-blocking by the role's
classification).

### Required Fixes (if any)
None blocking.
