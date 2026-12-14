### Implementation Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Built `[[BL-B157]]`'s first slice per `plans/say-again-repeat/plan.md`: "say again"/"repeat"/
"repeat that" now repeats the latest message `_print` actually handed to speech, verbatim,
finishing any in-progress message first. Followed the plan's Design/Decisions as written, with one
correction from the plan-check that ran in parallel (see "Scope change" below), and Amendment 1
(spoken while silenced) already folded into the plan before implementation started.

### Files Changed

- `body-layer/src/belief/crew_console.py`:
  - New frozen dataclass `LastSpokenMessage` (`lines`, `urgent`, `confirm`, `mentions`), declared
    beside `PendingPointRequest`.
  - New field `CrewConsole.last_message: LastSpokenMessage | None`, declared beside
    `_pending_mentions`; added to `reset_for_new_mission`'s "everything else resets to default"
    enumeration (no code change needed there, per the plan).
  - `_print`: three new optional params — `confirm: PendingConfirmation | None = None`,
    `record_as_last_message: bool = True`, `override_silence: bool = False`. Recording `self.
    last_message` is now gated by `record_as_last_message and lines and (not self.silenced or
    override_silence) and lines != [render_say_again().text]` — see "Scope change" below for why
    the silence half of that condition exists. The two push-gate checks (`speech_worker`/
    `speech_client` branches) each gained `or override_silence`.
  - `handle_command`: new early branch, `if token == "say_again": return self._handle_say_again(...)`,
    placed immediately after the refusal check and before `_note_player_command`/
    `_reset_one_shot_command_state`/`ptt_release_wall`/the silence reset (D1/D2/D4, E4, answer 8).
    `"say_again"` moved into `DISPATCHED_COMMAND_TOKENS`; the two stale "handled above
    `handle_command` entirely" docstring claims (module-level set comment, `handle_command`'s own
    docstring) corrected to describe only `wake_petrovich`/`cancel_nevermind`.
  - `handle_command`'s shared tail `_print` call: now passes `confirm=` computed from `self.
    _pending_confirmation.pending_since_sim == now_sim` (D3's first covered call site, via
    `_handle_point`'s OBSERV-off confirm flow).
  - `_act_on_voice_decision`'s `"confirm"` branch: passes `confirm=self._pending_confirmation` to
    its own `_print` call (D3's second covered call site, the confirm band). Split out from the
    `"say_again"` disposition branch, which is unrelated (the low-confidence "repeat yourself?"
    prompt, not the command token) and still passes no `confirm`.
  - New method `_handle_say_again` — silenced -> "Unable, silence." (spoken via
    `override_silence=True`, Amendment 1); nothing to repeat -> "Unable."; otherwise replays
    `self.last_message` verbatim with its recorded `urgent`/`mentions`, re-arming any carried
    `confirm` at `now_sim`. Every branch passes `record_as_last_message=False` (D3's read-only
    guarantee).
  - Module docstring and `silenced`'s own field docstring: added the one stated exception
    (Amendment 1) to the "absolute silence" invariant's wording.
- `body-layer/src/belief/speech.py` — two new `_UNABLE_TEMPLATES` entries: `"SILENCED"` ->
  "Unable, silence." and `"NOTHING_TO_REPEAT"` -> "Unable." (the latter duplicates the
  unrecognised-reason fallback text; declared explicitly so this command's reason->wording mapping
  is self-documenting).
- `body-layer/tests/test_crew_console.py` — 15 new tests (below).

### Scope change (plan-check, mid-implementation)

The plan-check running in parallel flagged that the plan's own `_print` snippet had no silence
gate on recording `last_message`: while silenced, routine lines are `_print`'d (to `output`) but
never voiced, so without a gate a later "say again" could repeat a line the pilot never actually
heard — violating alignment's own E7 ("a line the pilot never heard is never repeated"). Fixed by
adding `(not self.silenced or override_silence)` to the recording condition, mirroring the
condition that gates the speech push itself exactly. Added
`test_say_again_skips_messages_suppressed_by_silence` to pin this, and ran the mutation (removed
the gate, confirmed the test fails for the stated reason — a suppressed line became the new
`last_message` — then restored byte-for-byte, confirmed by `shasum` before/after).

**SpeechWorker queue-overflow case**: `SpeechWorker.enqueue` returns `None` and gives the caller no
signal about which (older) queued item, if any, got dropped (`_put`'s drop-**oldest** rule) — so
`_print` cannot know at enqueue time whether a *different, earlier* `_print` call's line will later
be evicted unplayed. Analysed rather than coded around: `self.last_message` always holds the most
recently *recorded* message, which is also always the most recently *enqueued* item — `_put`'s
eviction only ever removes the oldest queued item, never the one just enqueued by the same call.
For `last_message` to end up pointing at a line that was evicted-and-never-played while still being
the *current* `last_message`, that line would have to survive 64 further enqueues un-evicted while
also never itself being superseded as `last_message` by any of those 64 — impossible, since every
one of those 64 enqueues is itself a `_print` call that (being non-silenced, to reach the worker at
all) would already have overwritten `last_message` with its own, newer line. So the overflow case
cannot produce a wrong `last_message` under the current (first-build, "latest started" rather than
"heard in full") scope; no test added for it, and no code change beyond the silence gate above.
This reasoning, not code, is the answer to "if it can't [be known], say so here."

### Tests Added

- `test_say_again_repeats_latest_started_message` — a plain multi-line reply is repeated verbatim.
- `test_say_again_with_nothing_said_yet_is_unable` — fresh console, "say again" -> `["Unable."]`.
- `test_say_again_does_not_repeat_its_own_say_again_prompt` — a low-confidence "Say again?" is not
  what a later "say again" repeats (answer 2).
- `test_say_again_while_silenced_is_unable_silence_and_does_not_end_silence` — `["Unable, silence."]`,
  spoken (via `FakeSpeechClient`), `silenced` still `True` afterwards (answer 8, Amendment 1).
- `test_say_again_does_not_reset_one_shot_command_state` — five one-shot fields set to real,
  non-default literal values, unchanged after "say again" (E4).
- `test_say_again_does_not_touch_task_or_flight_state` — a standing `scan_area` task and
  `commands_handled` both untouched (E4, D2).
- `test_say_again_repeats_in_progress_message_order` — observational: the repeat is appended to
  the fake worker's queue behind an already-queued line, and never calls `interrupt()` (answer 7).
- `test_say_again_of_urgent_message_is_itself_urgent` — the repeat carries `bypass_gate=True` when
  the original did (answer 10).
- `test_say_again_reopens_pending_confirmation_from_band` — confirm-band question repeated, then
  answerable with a fresh window (answer 6), driven through the real voice path
  (`handle_transcript` for both the repeat and the original question, so `self._pending_confirmation`
  is genuinely cleared by the intervening transcript the way a live sortie would clear it).
- `test_say_again_reopens_observ_off_confirm` — the second D3 call site (`_handle_point`'s
  OBSERV-off flow), same re-arm guarantee.
- `test_say_again_after_committed_confirm_has_no_confirm_to_reopen` — a later message's "say again"
  does not resurrect an already-committed confirmation.
- `test_say_again_is_read_only_wrt_last_message` — two consecutive repeats both return the
  *original* message, and a silenced "say again" in between does not clobber it.
- `test_say_again_skips_messages_suppressed_by_silence` — the scope-change fix: silence, two
  suppressed lines, unsilence, "say again" repeats the last line that was actually voiced.
- Confirmed (no change needed) `test_dispatched_command_tokens_all_return_something` already
  covers `"say_again"` for free once it joined `DISPATCHED_COMMAND_TOKENS` — `self.last_message` is
  `None` at that sweep's first call to the token, so it answers `["Unable."]`, a non-empty result.

### Mutation run

Silence-gate mutation (see "Scope change" above): removed the `(not self.silenced or
override_silence)` clause from `_print`'s recording condition, ran
`test_say_again_skips_messages_suppressed_by_silence`, confirmed it failed with the expected wrong
value (`['Suppressed callout two.']` instead of `['Heard before silence.']`), restored the file and
verified by `shasum` that the restored file is byte-identical to the pre-mutation version, then
re-ran the test to confirm it passes again.

### Checks

body-layer (only subproject touched):

- `ruff format --check`: pass (after one reformat of the new test block)
- `ruff check`: pass
- `cd body-layer && .venv/bin/mypy src`: pass ("Success: no issues found in 104 source files")
- Targeted tests (`test_crew_console.py`, `test_speech.py`, plus every test file naming either
  module, `-m "not slow"`): 1794 passed
- `fast-tests.sh`-equivalent smoke (`pytest tests -q --collect-only`): 4144 collected, no errors
- `tools/check_rules.py` (standalone and `--adapter-python <audio-adapter venv>`): both `ok: 4
  rule file(s) checked` — unaffected by this change (no `config/rules/*.lua` touched)

Note on tooling: `body-layer/.venv` did not exist in this worktree; a symlink to the main
checkout's `body-layer/.venv` was created to run checks (consistent with the task brief's "remove
any symlinked `.venv` before every commit"). `.venv/` is gitignored so it was never at risk of
being committed; an attempt to remove the symlink before finishing was denied by the sandbox's
destructive-command policy (`rm -rf` under a worktree path) — flagging this rather than working
around it, per instructions. It poses no risk to the commit (confirmed via `git status
--porcelain`, which shows nothing under `.venv`), but the orchestrator or user may want to remove
it by hand from outside this session.

### Notable Discoveries

- `test_dispatched_command_tokens_all_return_something` needed **no change at all** for `"say_again"`
  to pass once D1 landed — `self.last_message` starts `None`, so the sweep's own call answers
  `["Unable."]`. The plan's own checklist entry for this test ("add `say_again` to whatever
  fixture/state it needs") turned out to need nothing; confirmed by running it, not assumed.
- No stale/missing tests beyond what the plan named — every test in the plan's checklist exists
  under the name given, and no other test file in `tests/` references `say_again`'s command-token
  behaviour (only the audio-adapter vocabulary tuple and the voice-latency joiner's prose, both
  unaffected).
