Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member talking over the in-game intercom. Nothing here touches
real hardware.

### Goal

Build `[[BL-B157]]`'s first build: when the pilot says "say again"/"repeat"/"repeat that", Petrovich
repeats the **latest message he started** (not "heard in full" — `[[BL-B158]]`, deferred), verbatim,
finishing any message currently in progress first, without touching any other state. `[[BL-B158]]`
("heard in full") and "Petrovich, say again" (alignment Q9 — agreed but explicitly not to be built)
are out of scope.

### What exists today (confirmed by reading the code)

- `"say_again"` is a real, recognised command token (`audio-adapter/src/vocabulary.py:533`, `("say
  again", "repeat", "repeat that")`). A confidently-matched utterance reaches `handle_command`
  with `token="say_again"` via `_act_on_voice_decision`'s `"act"` branch, exactly like any other
  command.
- Inside `CrewConsole.handle_command` (`body-layer/src/belief/crew_console.py:3725`), `"say_again"`
  is **not** one of `DISPATCHED_COMMAND_TOKENS`'s members, so it falls to the final `else` branch
  (`crew_console.py:3985`) — `logger.warning("no dispatch behaviour...")`, returns `[]`. Nothing is
  said. The module/method docstrings claiming `say_again` is "handled above `handle_command`
  entirely" (lines ~1106, ~3748) are **stale** — that claim is true for `wake_petrovich`/
  `cancel_nevermind` only; `say_again` the command token is a different thing from `"say_again"` the
  confirm-band `Disposition` (a low-confidence reply asking the *pilot* to repeat *himself*,
  `voice_commands.classify_response` → `render_say_again()`, "Say again?"). The two share a name by
  coincidence, not a design relationship.
- **Every call to `CrewConsole._print`" is one logical message** — already the project's own
  convention, stated in `_print`'s docstring (`mentions` param: "every line in `lines` is one
  logical reply/line-batch about the same subject(s)"). This is the natural unit for "the message he
  just started": `report_all`'s three-contact report is one `_print` call with several lines; a
  confirm question is one `_print` call with one line. Matches alignment answer 1 exactly ("a
  message is what the pilot hears as one message ... however it is split into lines internally").
  No new "what counts as one message" logic is needed — `_print`'s existing call granularity already
  **is** that boundary.
- `_print`'s `bypass_gate` parameter is already "urgent" (threaded to `SpeechWorker.enqueue`'s own
  `bypass_gate`, which calls `interrupt()` — clears the queue, stops in-flight playback — before the
  urgent line joins the now-empty queue). A routine (non-urgent) line is simply appended to the FIFO
  queue behind whatever is already queued/playing. This means **Q7 (repeat goes after the
  in-progress message, before queued lines) and Q10 (an urgent message's repeat is itself urgent)
  both fall out of the existing queue mechanics for free** — replaying with the recorded `urgent`
  flag and letting the normal `_print`/`SpeechWorker` path handle it needs no new ordering code.
- `self.silenced` gates `SpeechWorker.enqueue`/`speech_client.push_speech` only, never console
  `output` (`_print`'s own docstring). This is the project's "absolute silence" invariant
  (`plans/silence-command/plan.md`, user direction 2026-10-04): nothing is spoken while silenced, not
  even an urgent callout. `handle_command`'s preamble ends silence (`self.silenced = False`) for
  **every** token except `"silence"` itself — before `"say_again"` is added, it would be no
  exception, which is exactly the behaviour alignment answer 8 rejects.
- The confirm band (`PendingConfirmation`, `voice_commands.py:382`) is cleared (`self.
  _pending_confirmation = None`) by `handle_transcript` **unconditionally**, the instant *any*
  transcript arrives inside `CONFIRM_WINDOW_S` (`crew_console.py:7449-7453`) — including a "say
  again" itself, since `classify_yes_no` resolves a matched command token to `"other"`, falling
  through past the affirm/negative branches to ordinary dispatch. **So by the time `handle_command`
  sees `token="say_again"`, any confirmation that was pending a moment ago is already gone from
  `self._pending_confirmation`.** Re-arming it for answer 6 cannot read `self._pending_confirmation`
  at `say_again`-dispatch time — it must be captured earlier, at the moment the confirm question was
  **first spoken** (see Decision D3 below), independent of whatever happens to
  `self._pending_confirmation` afterwards.

### Affected files

- `body-layer/src/belief/crew_console.py` — all of the production change:
  - a new small frozen dataclass, `LastSpokenMessage` (`lines: list[str]`, `urgent: bool`,
    `confirm: PendingConfirmation | None`, `mentions: list[Mention] | None`), declared near
    `PendingPointRequest`/`PendingConfirmation`.
  - a new `CrewConsole` field, `last_message: LastSpokenMessage | None = field(default=None,
    repr=False)`, declared beside `_referent_memory`.
  - `_print` (`crew_console.py:7979`): two new optional keyword parameters —
    `confirm: PendingConfirmation | None = None` and `record_as_last_message: bool = True` — plus a
    few lines recording `self.last_message` when `record_as_last_message` and `lines` is non-empty
    and `lines != [render_say_again().text]` (excludes the confirm-band's own "Say again?" prompt —
    answer 2/3, below).
  - `handle_command` (`crew_console.py:3725`): a new early branch, `if token == "say_again": return
    self._handle_say_again(now_sim, correlation_id=correlation_id)`, placed immediately after the
    existing `_refusal_response` check and **before** `_note_player_command()`/
    `_reset_one_shot_command_state()`/the `self.silenced = False` line — this is what keeps the
    repeat out of the per-command reset (E4) and out of silence-ending (answer 8).
  - `handle_command`'s shared tail `_print` call (`crew_console.py:3987-3994`): pass
    `confirm=self._pending_confirmation if self._pending_confirmation is not None and self.
    _pending_confirmation.pending_since_sim == now_sim else None` — see Decision D3.
  - `_act_on_voice_decision`'s `"confirm"` branch (`crew_console.py:7606-7621`): pass
    `confirm=self._pending_confirmation` to its own `_print` call (the object was just constructed
    three lines above, in the same function — unambiguous).
  - a new method, `_handle_say_again(self, now_sim: float, correlation_id: str | None) -> list[str]`
    (full behaviour in "Design" below).
  - two new `render_unable` reasons in `belief/speech.py`'s `_UNABLE_TEMPLATES`: `"SILENCED"` →
    `"Unable, silence."` and `"NOTHING_TO_REPEAT"` → `"Unable."`.
  - move `"say_again"` from the exclusion list into `DISPATCHED_COMMAND_TOKENS` (Decision D1) and
    update the two stale docstrings that currently claim it never reaches `handle_command`
    (`crew_console.py` lines ~1106-1108 and ~3748-3750).
  - `reset_for_new_mission`'s docstring (`crew_console.py:2345`) already resets every field not in
    its explicit pass-through list to its dataclass default — `last_message` needs **no code
    change** there, only adding its name to the enumerated "everything else resets to default" list
    for the doc's own stated completeness.
- `body-layer/src/belief/speech.py` — the two new `_UNABLE_TEMPLATES` entries above.
- `body-layer/tests/test_crew_console.py` — new tests (see checklist).

### Design: `_handle_say_again`

```python
def _handle_say_again(self, now_sim: float, correlation_id: str | None) -> list[str]:
    if self.silenced:
        lines = [render_unable("SILENCED").text]
        self._print(lines, now_sim, correlation_id=correlation_id,
                    record_as_last_message=False)
        return lines
    last = self.last_message
    if last is None:
        lines = [render_unable("NOTHING_TO_REPEAT").text]
        self._print(lines, now_sim, correlation_id=correlation_id,
                    record_as_last_message=False)
        return lines
    confirm = None
    if last.confirm is not None:
        self._pending_confirmation = replace(last.confirm, pending_since_sim=now_sim)
        self._confirmation_expired_sim = None
        confirm = self._pending_confirmation
    lines = list(last.lines)
    self._print(lines, now_sim, bypass_gate=last.urgent, correlation_id=correlation_id,
                mentions=last.mentions, confirm=confirm, record_as_last_message=False)
    return lines
```

Every branch calls `_print` with `record_as_last_message=False` — "say again" is a **read** of
`last_message`, never a write to it. This is what keeps "Unable, silence."/"Unable, nothing to
repeat." from clobbering the real content behind them (so silence ending, or a later genuine
message, still leaves the *original* content repeatable), and keeps a chain of several consecutive
"say again"s idempotent rather than each one repeating the previous repeat's own echo.

### Decisions

- **D1 — `"say_again"` joins `DISPATCHED_COMMAND_TOKENS`.** It now has real dispatch behaviour
  inside `handle_command` (an early branch, not the generic `elif` chain, but still inside this
  method) — the existing `test_dispatched_command_tokens_all_return_something` regression test
  should cover it for free rather than be bypassed for it.
- **D2 — `commands_handled` is not incremented for `say_again`.** The early-return branch skips
  `_note_player_command()` along with the rest of the per-dispatch preamble. `commands_handled`
  drives `body.py`'s "any command lowers the binoculars" check (`body.py:3683`), whose own comment
  pairs it with silence-ending ("as a command for `commands_handled`/silence-ending purposes") —
  since answer 8 deliberately breaks the silence-ending half of that pairing for `say_again`, this
  plan breaks the `commands_handled` half the same way, for the same reason: minimal surface, "say
  again" changes nothing else (E4's own wording). Low-stakes; easy to revisit if Reviewer disagrees
  — flip it by moving the `_handle_say_again` call to after `_note_player_command()` alone (not the
  one-shot reset).
- **D3 — the confirm snapshot is captured once, at the moment the question is *first spoken*, not
  read back from `self._pending_confirmation` at repeat time.** As the "What exists today" section
  above shows, `self._pending_confirmation` is already cleared by the time `handle_command` sees
  `token="say_again"`, so reading it there would never see anything to re-arm for the one scenario
  that matters most (the pilot saying "say again" *during* the confirm window). Instead,
  `LastSpokenMessage.confirm` is set once, when `_print` first speaks the confirm question, and
  survives independently of whatever later happens to `self._pending_confirmation` (cleared on
  expiry, replaced by a new question, or committed) because nothing in this codebase mutates a
  `PendingConfirmation` object in place — it is always replaced wholesale or set to `None` (grepped,
  confirmed) — so holding a plain reference to the original object is safe.
  - Covered call sites: the confirm band's own low-confidence `"confirm"` disposition
    (`_act_on_voice_decision`), and the OBSERV-off confirm flow (`_handle_observ_off`, via
    `handle_command`'s shared tail). These are the two realistic cases from the alignment doc's own
    findings (the band confirm, and the attack-run/OBSERV-off style confirm vignette).
  - **Known gap, not built**: the brain-reply-driven confirms (`_handle_brain_confirm`'s `CONFIRM
    <token>`, `_handle_brain_ask`'s single-survivor pick) are not wired to this snapshot. Repeating
    one of those replays the text correctly but does not re-arm the window — a plain repeat only.
    Flagged in Risks; narrower plumbing than this side quest's scope justifies, and the user's own
    vignette (finding 2) was the band/OBSERV-off kind, not a brain-turn confirm.
- **D4 — "Unable, silence." is subject to the existing silence gate, not a new override.** It goes
  through the ordinary `_print` call, so while `self.silenced` is `True` it prints to `output` (the
  console/text surface) but is **not** pushed to speech — same as any other reply spoken during
  silence would be, if one could be. This is not a gap: `_print`'s own docstring is explicit that
  `self.silenced` gates `speech_client`/`speech_worker` only, "regardless of `bypass_gate`," and the
  project's "absolute silence" invariant (shown to the user before being accepted) is that nothing
  is spoken while silenced, full stop. The user's answer 8 names the *content* of the reply, not a
  request to carve a new exception into that invariant — flagged explicitly here so Reviewer/the
  user can object if this reading is wrong.
- **D5 — `drain_effector_speech`'s per-poll batch (`crew_console.py:2789`, `self._print(list
  (spoken), now_sim)`) is accepted as one "message" for repeat purposes, even though it can in
  principle bundle two unrelated completed switch sequences that finish in the same poll.** This
  matches the existing "one `_print` call = one message" convention used everywhere else (e.g.
  `report_all`'s multi-contact report), and the rare coincidence of two sequences completing on the
  exact same poll is not worth special-casing for a side quest. Flagged in Risks.

### Risks & Unknowns

- The confirm-rearm heuristic at `handle_command`'s shared tail (`self._pending_confirmation.
  pending_since_sim == now_sim`) is scoped to that one call site specifically because it is
  synchronous and single-shot within one `handle_command` call — nothing else can run between a
  handler creating the `PendingConfirmation` and this same tail `_print` call. Do not generalise this
  timestamp-equality check into `_print` itself or any other call site — there, an unrelated message
  drained in the same poll (same `now_sim`) as a dispatch that happened to create a confirmation
  could be mis-tagged.
- D3's known gap (brain-reply confirms not re-armable via repeat) — acceptable for this build, named
  so it is not rediscovered as a surprise.
- D5's effector-speech batching — acceptable, named.
- No new tunable constant is introduced (no new timing/threshold value) — `tuning.py`/
  `config/defaults.toml` are untouched by this change.

### Test checklist (grep-able)

- `test_say_again_repeats_latest_started_message` — a plain multi-line reply (e.g. `report_all`'s
  three-line report) followed by `"say_again"` returns the same lines verbatim.
- `test_say_again_with_nothing_said_yet_is_unable` — fresh `CrewConsole`, `"say_again"` before
  anything else was ever printed → `["Unable."]`.
- `test_say_again_does_not_repeat_its_own_say_again_prompt` — drive a low-confidence utterance to
  get `render_say_again()`'s "Say again?" spoken, then `"say_again"` → `["Unable."]` (answer 2/3),
  not "Say again?" echoed back.
- `test_say_again_while_silenced_is_unable_silence_and_does_not_end_silence` — `silenced=True`,
  `"say_again"` → `["Unable, silence."]`, and `self.silenced` is still `True` afterwards (answer 8).
- `test_say_again_does_not_reset_one_shot_command_state` — set `attack_run_transition`/
  `observ_transition`/etc. to a sentinel value, dispatch `"say_again"`, assert every field
  `_reset_one_shot_command_state` would have cleared is unchanged (E4).
- `test_say_again_does_not_touch_task_or_flight_state` — a standing `scan_area`/`watch_contact` task
  and/or `flight_control`-adjacent state untouched across a `"say_again"` dispatch.
- `test_say_again_repeats_in_progress_message_order` — exercise `SpeechWorker`'s FIFO directly (a
  fake `SpeechClient`): a routine line already queued, then `"say_again"` dispatched — assert the
  repeat is enqueued **after** the in-progress/queued line, not ahead of it (answer 7). Can be a
  `SpeechWorker`-level test rather than a full `CrewConsole` one if that is cheaper to write.
  observational.
- `test_say_again_of_urgent_message_is_itself_urgent` — a message spoken with `bypass_gate=True`,
  then `"say_again"` → the repeat's own `_print` call also carries `bypass_gate=True` (assert via a
  fake `SpeechWorker`/`SpeechClient` capturing the `urgent` flag, or `scheduler.note_urgent` being
  called) (answer 10).
- `test_say_again_reopens_pending_confirmation_from_band` — low-confidence utterance → `"Confirm:
  ...?"` spoken (band path) → before/after the window, `"say_again"` → repeats the confirm question,
  and a subsequent `"yes"`-shaped transcript commits the original token (answer 6).
- `test_say_again_reopens_observ_off_confirm` — same shape via `_handle_observ_off`'s confirm flow.
- `test_say_again_after_committed_confirm_has_no_confirm_to_reopen` — commit a confirm (`"yes"`),
  dispatch some other command, then `"say_again"` on *that* later message must not resurrect the
  already-committed confirmation.
- `test_say_again_is_read_only_wrt_last_message` — two consecutive `"say_again"` dispatches both
  repeat the *original* message, not the first repeat's own echo, and a genuine new message spoken
  after silence ends is still reachable by a later `"say_again"` even though "Unable, silence." was
  spoken in between.
- `test_dispatched_command_tokens_all_return_something` (existing) — add `"say_again"` to whatever
  fixture/state it needs to dispatch cleanly (D1).
- `grep -n '"say_again"' body-layer/src/belief/crew_console.py` — Reviewer check that the two stale
  "handled above `handle_command` entirely" docstring claims were updated, not left to describe
  `wake_petrovich`/`cancel_nevermind` only while silently including `say_again` in their prose.

### Second-order effect

`[[BL-B158]]` ("heard in full") slots in later as a change to *when* `LastSpokenMessage` is captured
and whether a given message counts as eligible to repeat (playback-finished timing instead of
"was printed via `_print` at all") — it does not need to touch `_handle_say_again`'s own logic, the
confirm re-arm, or the ordering/urgency replay, all of which are independent of what "latest" means.
Building `last_message`/`LastSpokenMessage` now as a dataclass (rather than, say, a bare tuple)
leaves room for `[[BL-B158]]` to add a `finished_playing_sim: float | None` field later without
reshaping this change.

### Amendment 1 (user, 2026-12-12)

Put to the user: D4 — is "Unable, silence." spoken while he is silenced, given the absolute-silence
rule? Suggestion: speak it; silence holds back everything except his direct answer to the pilot's
"say again". D2 ("say again" does not count as a new command — no binocular lowering, no other
per-command side effect) was stated as the main loop's default and not objected to. User,
verbatim: *"2 - yes"* (to "should he speak 'Unable, silence'?").

So:

- **D4 reversed: "Unable, silence." is spoken.** The silence rule gains one stated exception: his
  direct answer to the pilot's "say again" while silenced. Silence itself stays on; no other line
  is let through. Update the silence docs/invariant where it is written, and test that nothing
  else leaks.
- **D2 stands.**
