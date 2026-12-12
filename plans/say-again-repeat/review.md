### Review Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member talking over the in-game intercom, nothing here touches
real hardware.

Reviewed `feature/say-again-repeat` (HEAD `54dd3a8c`) against `plans/say-again-repeat/plan.md`
(including Amendment 1), `alignment.md`'s E1-E7 and the plan check's E7 finding, and
`implementation.md`. The build matches the plan closely, including the one mid-implementation
correction the plan-check flagged in parallel (the silence-gated `last_message` write). Walked
every `_print` call site for the two new parameters (`confirm`, `record_as_last_message`,
`override_silence`) by grep — only the planned two call sites pass `confirm`, and only
`_handle_say_again` uses `record_as_last_message=False`/`override_silence=True`. All plan
checklist tests exist under the names given and pass; the two stale "handled above
`handle_command` entirely" docstring claims no longer mention `say_again`
(`grep -n '"say_again"'` confirms the three remaining hits are the dispatcher entry, the early
branch, and the unrelated confirm-band disposition).

Checked against invariants: no omniscience boundary touched, no world-model/coordinate code
touched, no new float parsed from outside the process, no new tunable constant (plan's own
Decisions note confirms this, and `config/defaults.toml` is untouched in the diff), no new
vocabulary (`say_again`'s phrases were already in `audio-adapter/src/vocabulary.py` before this
branch — `test_vocabulary.py`'s prompt-coverage test is unaffected). `[[BL-B158]]`'s "second-order
effect" claim (the dataclass shape absorbs a later `finished_playing_sim` field without reshaping
`_handle_say_again`) checks out by inspection of `LastSpokenMessage`'s fields and
`_handle_say_again`'s own logic.

D3's known gap (brain-reply-driven confirms not re-armable) and D5 (effector-speech batching
accepted as one "message") are both stated plainly in the plan/implementation docs, not hidden —
consistent with this project's standard for a disclosed gap vs. a silent one.

### Required Fixes

None.

### Optional Refinements

- **The `last_message` recording happens before the push is attempted, not after it succeeds** —
  `_print`'s recording block runs ahead of the per-line loop that calls
  `speech_worker.enqueue`/`speech_client.push_speech`. The implementation's overflow analysis
  (`implementation.md` "SpeechWorker queue-overflow case") rigorously rules out the drop-oldest
  eviction case, but a line whose `push_speech` call itself fails (`AudioAdapterError`, caught and
  logged, `crew_console.py:8481-8497`) is recorded as `last_message` exactly as if it had reached
  the pilot's ears — this is the same shape as the overflow case the plan already named and
  accepted, just a different cause (audio-adapter unreachable, not queue pressure). In production
  `body.py` always configures a `speech_worker` (`BL-B96`), so the synchronous `speech_client`
  branch with its own try/except is effectively a test/legacy path and this is a theoretical edge
  case, not a live one — worth a one-line note in Risks if `[[BL-B158]]` revisits this area, not a
  blocker here.
  **Rejected by the user at DoD, 2026-12-12** — put to the user as a candidate consideration for
  `[[BL-B158]]`. User, verbatim: *"BL-B158 - reject, network topology outages or service not
  running are out of scope."* Our reading, stated on the user's behalf: the rejection is scoped to
  this one outage/unreachable-service case, not to `[[BL-B158]]` itself, which stays open for its
  own "heard in full at ICS press" item. See `body-layer/ROADMAP/BL-B158.md` for the recorded
  rejection.
- `body-layer/ROADMAP/BL-B157.md` still reads `#status/in-progress`/`[~]` — expected at this point
  (DoD/merge update it), flagging only so it isn't mistaken for an oversight.

### Verdict

APPROVED

### Review Confidence

Full read — plan, alignment doc (including the plan-check's own findings), implementation summary,
the full `crew_console.py`/`speech.py` diff read line by line, every new test read, every `_print`
call site grepped for the new parameters, and body-layer's format/lint/mypy/fast-tests/
`check_rules.py` all run and passing in this worktree.
