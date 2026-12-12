## Security Deep Analysis: say-again-repeat (BL-B157)

Batch: feature/say-again-repeat, commit range `origin/main..54dd3a8ce8cf313aa100614f355d23a4d2cb96b8`
(single-stage batch; worktree fast-forwarded from `fa2cafbb` to the branch tip before review).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

### Dependency Status

No dependency change. No new package, no new listener, no new network surface — this feature is
entirely in-process state inside `CrewConsole` (body-layer), reached only through the existing
voice-command dispatch path (`handle_command`/`_act_on_voice_decision`), which is out of scope per
the LAN-commands-not-a-threat rule.

### Focus areas (from the brief)

**1. Stored last message replayed to speech — size bounds, origin bypass.**
`LastSpokenMessage` holds exactly one message, overwritten on each qualifying `_print` call (never
appended/accumulated), so there is no unbounded growth or memory-exhaustion vector from repeated
"say again" use. The `lines`/`mentions`/`urgent` fields are a verbatim copy of content that was
already validated and already pushed through the normal `_print` → `speech_worker.enqueue` /
`speech_client.push_speech` path at the time it was first spoken — whether that content originated
from a template, the belief layer, or a brain/LLM reply. "Say again" replays it through that same
path a second time; it introduces no new text source, no new formatting/parsing step, and no way
for brain-originated text to reach speech other than how it already does on first utterance. No
bypass of an existing check was found: recording into `last_message` is gated by the identical
condition that gates the real speech push (`not self.silenced or override_silence`,
`crew_console.py:8450-8459`), so a line that was never actually spoken (silenced, no
speech_client/worker configured... no — the gate mirrors the silence check, not the backend
presence) cannot become a later replay target.

**2. Confirm re-arm — must not resurrect a committed or expired command.**
`last.confirm` is a snapshot taken once, at the moment `_print` first spoke a confirm question
(`_act_on_voice_decision`'s `"confirm"` branch, and `handle_command`'s shared tail via the
`pending_since_sim == now_sim` timestamp match). `last_message` as a whole is overwritten by *any*
later qualifying `_print` call, including the one that follows a commit (`"yes"`/`"no"` dispatch)
or a new unrelated message — so by the time a committed confirm could be "resurrected," it is no
longer `self.last_message` at all unless nothing else was ever said afterward, in which case
re-arming it is the intended design (alignment answer 6: re-open the same question, fresh window).
Re-arming only ever recreates a `PendingConfirmation` for a token that is still sitting as the
*most recent* thing Petrovich said — it cannot plant a confirmation for an arbitrary or stale
token, and it cannot act on anything by itself (replaying the question still requires a subsequent
affirmative reply to commit). This is normal command-replay logic, not a security boundary — per
the project's standing rule, a LAN peer able to send voice-equivalent commands is already assumed
able to answer "yes" to a live confirm window with or without this feature, so re-arming the window
does not create a new capability for that actor. The one functional gap already named in the plan
(D3: brain-reply-driven confirms, e.g. `CONFIRM <token>`, are not wired to the snapshot, so
repeating one is a plain echo with no re-armed window) is a behavioural limitation, not an
exploitable one — it fails safe (no re-arm happens) rather than open.

**3. `override_silence` on `_print` — reachability.**
Grepped every call site: `override_silence=True` appears exactly once, inside
`_handle_say_again`'s `self.silenced` branch (`crew_console.py:4144`), gated by `token ==
"say_again"` reaching that early branch in `handle_command`. Every other `_print` call in the diff
and in the pre-existing code omits the kwarg and gets the default `False`. It is a plain Python
keyword argument set by code, not derived from or settable through any external payload (voice
transcript text, brain/LLM reply, or LAN input) — there is no path by which received data could
cause a different caller to pass `True`. Confirmed scoped as intended.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `crew_console.py:8450-8465` | New field write (`self.last_message = ...`) gated on `silenced`/`override_silence`/content | Correctly mirrors the speech-push gate; no suppressed-line leak into replay | None |
| `crew_console.py:4144` | Sole `override_silence=True` call site | Confirmed unreachable from any other path by grep | None |
| `crew_console.py:4113-4172` (`_handle_say_again`) | No shell/eval/dostring/subprocess/pickle; pure in-process dataclass read/replay | No code-execution surface | None |
| `speech.py` new `_UNABLE_TEMPLATES` entries | Static strings, no interpolation of external data | None | None |
| `plans/say-again-repeat/*.md`, `body-layer/ROADMAP/BL-B157.md`, `BL-B158.md` | New docs | Checked for secrets/credentials/LAN addresses (`grep -niE 'api.?key\|secret\|password\|token\s*=\|192\.168\|10\.\d+\.\d+\.\d+\|AKIA'`) — no hits beyond the string `token` used as the voice-command-token variable name | None |

No new dependency, no new listener, no file-path construction from external data, no
deserialization of untrusted data introduced by this change.

### Passed to Reviewer

(None — nothing player-experience-correctness-shaped was found beyond what the plan and
plan-aligner already flagged, e.g. D3's known brain-confirm gap and D5's effector-speech batching,
both already tracked in the plan's own Risks section.)

### Verdict

APPROVED

### Filed / not filed

No new findings required filing — both focus-area questions resolved to "no issue" on inspection,
and the one pre-existing functional gap (D3, brain-reply confirms not re-armable) is already named
in `plans/say-again-repeat/plan.md` Risks and tracked as the deferred `[[BL-B158]]`/known-gap note,
not a new security backlog item.
