# BL-B157 "say again" repeat: behaviour alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member talking over the in-game intercom. Nothing here touches
real hardware.

## Goal check — 2026-12-12

**Verdict:** CONCERNS

Two assumptions that a planner would fill the obvious way break the expectations below: what
"heard in full" is measured against (E1), and what happens to an open confirm question (E5).
Both are settled by a decision, not by the user's flying.

### Why

The pilot missed or half-heard Petrovich's last message, usually because something else had his
attention: flying low, his own radio, or Petrovich starting another line on top of it. He asks
for it again so he can **act on that information** (turn toward a threat, find a contact, answer
a question) without guessing. Asked why once more, the answer is: the crew contract is that
nothing Petrovich reports is lost just because the pilot was busy at that moment. The user's
"in full at ICS press" rule follows from this. What the pilot is asking about is the last thing
he could have heard all of. A line that had just started is not it.

### Player expectations

- **E1**: When the pilot says "say again", he hears the last message that had **finished playing
  in the cockpit** before he pressed the intercom (ICS) trigger. A message that was still playing
  at the press does not count, even if it later plays out. *(User's words.)*
- **E2**: If a message was playing when he pressed, it finishes first, and then the repeat comes.
  The repeat is not cut in mid-sentence. *(User's words: "Ok to finish ongoing message first".)*
- **E3**: The repeat is the **same words** he missed, not a newly composed report. *(derived:
  "repeat" in standard RT, and the user's wording "repeats latest transmission". Q4 confirms.)*
- **E4**: Saying "say again" changes nothing else. No task, scan, watch, attack-run state or
  control handover is started, ended or reset by it. *(derived: the pilot is asking to listen,
  not to command.)*
- **E5**: If the last message was a question to him ("Confirm …?"), the repeat is a question he
  **can still answer**. A "yes" after the repeated question commits it. *(derived: he missed the
  question so that he could answer it.)*
- **E6**: "Say again" always gets an audible answer: the repeat, or a short line saying there is
  nothing to repeat. It never gets silence. *(derived from the project rule that a heard command
  answered with silence is the defect `voice-command-completeness` existed to fix, and from
  `project_say_again_vs_unable`: understood but not possible means "unable".)*
- **E7**: A line the pilot never heard (suppressed by "silence", dropped, or abandoned before it
  started) is never what gets repeated. *(Follows from E1.)*

### What "say again" does today

**It does nothing audible.** `say_again` ("say again" / "repeat" / "repeat that") is a recognised
token (`audio-adapter/src/vocabulary.py:533`). Body-layer's comments say it is "handled above
`handle_command`", but nothing handles it. `voice_commands.classify_response` has no exclusion
for it, so a clearly heard "say again" goes to `handle_command`, which does the following:

- It counts as a player command and **ends silence**.
- It clears the per-dispatch one-shot state.
- It falls into the "no dispatch behaviour for command token" branch
  (`crew_console.py:3985`), which logs a warning and **returns nothing**.

A low-confidence "say again" would instead get "Confirm: say again?". Separately, "**Petrovich**,
say again" goes to the brain as free text. That is by design: the user's AA-B7 rule is that the
name at the start means free text for the brain. Whatever the brain says in reply is not a
repeat.

### Open assumptions

- **"Finished" means finished playing in the cockpit.** Serves the why: the cockpit playback end.
  Would not: the point where audio-adapter's `/speak` returns or the speech worker's push
  completes. On the real DCS path (`--target aircraft-layer`), that point is only the moment the
  collector's queue accepted the clip (`audio-adapter/src/server.py:340-347`), so a line that is
  queued but not yet played would count as "heard in full". That is the exact case the user's
  rule excludes. **This is a CONCERN for E1.**
- **An open confirm question.** Serves the why: the repeated question is answerable again
  (re-opened with a fresh window). Would not: today's behaviour, which consumes the pending
  confirmation on any transcript inside the window (`crew_console.py:7453`). The "say again"
  itself then closes the question, the repeat asks it, and the pilot's "yes" lands on nothing.
  He gets "Say again?" or a brain reply. **This is a CONCERN for E5.**
- **What counts as one transmission.** Petrovich can answer one command or event with several
  lines; a report over several contacts or a memory read-back are examples. Serves the why: one
  reply (all lines produced together) is one transmission, and "in full" means its last line had
  finished. Would not: one line. Then "say again" after a three-contact report gives only the
  third contact, with no context. *(Q1)*
- **Routing through the command dispatcher.** Serves the why: "say again" leaves task and flight
  state alone (E4). Would not: a new branch in `handle_command` after its shared preamble, which
  runs the per-dispatch reset. Ending silence there is probably right (Q8); the rest is not
  wanted.
- **Order against lines held while the trigger was down.** Serves the why: the repeat comes
  straight after the message in progress, ahead of routine lines queued during the press. Those
  are newer, and he asked for the old one first. Would not: putting the repeat at the back of the
  queue behind newer callouts. *(Q7)*
- **The reference moment is the ICS press, not when the command is recognised.** Recognition
  takes seconds after release, and more lines can finish meanwhile. The user's words settle this:
  remember what had finished at press time.
- **Radio PTT.** Settled by existing code, so no question: voice capture is intercom-only, and a
  press that reaches the radio stop discards the capture (`audio-adapter/src/ptt_source.py`). A
  "say again" over the radio is meant for someone else.

### Findings

1. **"Heard in full" is not observable on the real cockpit path today**: lens Purpose / World
   truth.
   - Assumption: the speech worker's "push done" means "played".
   - In the sim: on `--target aircraft-layer`, the push returns when the collector has queued the
     clip. Playback happens later, on the aircraft-layer worker thread.
   - The pilot would see: he presses ICS while a line is still queued or playing, says "say
     again", and hears that line again. It is the line he did not hear in full, which is the
     exact case he asked not to get.
   - Grounded in: the user's words in BL-B157, and `audio-adapter/src/server.py`'s own comment on
     what `deliver_duration_s` means.
   - Suggests: the plan must name where "playback finished" comes from on the DCS path, and how
     the press time is lined up with it on the same clock.
2. **"Say again" in reply to "Confirm …?" today kills the question**: lens Crew sense / Non-obvious
   case.
   - Vignette: Petrovich asks "Confirm, attack run on the tank at 2 o'clock?" while the pilot is
     manoeuvring. The pilot says "say again", hears the question, and says "yes". Nothing
     happens, or he gets "Say again?".
   - Grounded in: `crew_console.py:7449-7454` (any transcript inside the window clears the pending
     confirmation).
   - Suggests: the repeat of a confirm question re-opens it (Q6).
3. **Cut-off lines: rule versus intent**: lens Non-obvious case.
   - Vignette: the pilot says "stop" halfway through a threat callout to talk to the ground,
     then says "say again". By the user's rule, the cut line was never heard in full, so he gets
     the message before it, which may be older and about something else.
   - Grounded in: the user's rule read literally. Whether he wants the cut line instead is a
     question (Q5), not a finding against the rule.
4. **The pilot might say "Petrovich, say again"**: lens Crew sense.
   - By the user's own AA-B7 direction, this goes to the brain as free text. It is a question
     whether naming him should still give the plain repeat (Q9).

### Questions for the user

1. **A reply of several lines** (for example a report on three contacts): is "say again" the
   whole reply, or only its last line? *Suggest: the whole reply. A reply still playing at your
   press counts as not heard, like a single line.*
2. **His own "Say again?" as the last message**: if your command was not understood, he said
   "Say again?", and you missed that, should "say again" repeat "Say again?"? *Suggest: yes,
   verbatim. It tells you your command did not get through.*
3. **Nothing to repeat yet** (start of the mission, or everything so far was cut off): what does
   he say? *Suggest: "Unable, nothing to repeat."*
4. **Wording of the repeat**: the exact same words, or prefixed with "I say again", or a fresh
   report with current numbers (a bearing that has moved since)? *Suggest: the exact same words
   with no prefix. A fresh report is a different command ("report").*
5. **You said "stop" mid-line and then "say again"**: should you get the line you cut off, or
   the last one you heard in full? *Suggest: the one you cut off, because you stopped it to talk,
   not because you did not want it. This departs from the literal rule, so it is your call.*
6. **He asked "Confirm …?" and you said "say again"**: after the repeat, can you still answer
   "yes", with the question open again for its full time? *Suggest: yes.*
7. **Lines that queued up while you held the trigger**: does the repeat go first, before them?
   *Suggest: yes. The message in progress finishes, then the repeat, then the queued lines.*
8. **While he is silenced**: should "say again" end silence and repeat the last line you heard
   before silence? *Suggest: yes, like every other command. Lines muted by silence never count.*
9. **"Petrovich, say again"**: should it give the same plain repeat, even though his name
   normally sends speech to the brain? *Suggest: yes. You should not have to remember that naming
   him changes what "say again" does.*
10. **Urgent lines**: if the last message you heard in full was an urgent threat call, is the
    repeat also spoken urgently, interrupting whatever he is saying? *Suggest: no. Repeat it in
    the normal order per Q7; a new urgent call still interrupts as it does today.*

### Answers (user, 2026-12-12)

Before these, on concern 1 (user, verbatim): *"Heard in full - first build just repeating latest
started message. File "heard in full" determination for later."* → `[[BL-B158]]`.

The ten questions were put with suggestions ("reply only where you disagree"). User, verbatim:

> *"1 - what is several lines in this case?*
> *  - for me eg. contact report is one message. I don't know if it is split to lines internally.*
> *2 - "unable"*
> *3 - "unable"*
> *4 - as suggested*
> *5 - as suggested*
> *6 - yes*
> *8 - "unable, silence"*
> *9 - yes, but very unlikely case. Do not build.*
> *10 - yes*
> *7 - yes"*

So:

1. **A "message" is what the pilot hears as one message** — e.g. a contact report — however it is
   split into lines internally. The repeat gives the whole message. (Main-loop reading: one
   callout, or one reply to one command, is one message.)
2. **His own last "Say again?" is not repeated:** "Say again" from the pilot then answers
   "Unable." (main-loop reading of "unable").
3. **Nothing to repeat yet:** "Unable."
4. **Same words, no "I say again" prefix.**
5. **After "stop" cut a line off, the repeat gives the line that was cut** (a deliberate departure
   from the literal heard-in-full rule; with BL-B157's first build repeating the latest started
   message, this is the same message anyway).
6. **A repeated "Confirm …?" can be answered**, with the full answer window again.
7. **Order:** the message in progress finishes, then the repeat, then lines that queued while he
   held the trigger.
8. **While silenced:** "Unable, silence." — "say again" does **not** end silence (replaces the
   suggestion).
9. **"Petrovich, say again" → the same repeat: agreed, but very unlikely — do not build.**
10. **The repeat of an urgent call is itself urgent** — the user answered "yes" to "is the repeat
    of an urgent threat call itself urgent, interrupting?", which **replaces the suggestion** (no).
    Item 7's order holds for ordinary messages; an urgent message's repeat goes out urgently.

## Plan check — 2026-12-12

**Verdict:** CONCERNS

| expectation | stage | status |
|---|---|---|
| E1 (heard in full at ICS press) | Goal section + Second-order effect | deferred → [[BL-B158]] — BL-B158.md itself states the same "heard in full" determination as its own scope; first build repeats the latest *started* message instead, by the user's own 2026-12-12 answer |
| E2 (finish in-progress message, then repeat) | `_handle_say_again` + existing `SpeechWorker` FIFO (non-urgent lines append behind what's playing/queued) | met |
| E3 (same words, no new composition) | `_handle_say_again`: `lines = list(last.lines)` | met |
| E4 (no other state touched) | `handle_command` early branch before `_note_player_command`/`_reset_one_shot_command_state`/`self.silenced = False`; D1/D2 | met |
| E5 (repeated confirm question is answerable) | D3 — `LastSpokenMessage.confirm` snapshot at first-spoken time, re-armed in `_handle_say_again` | met, narrowed — D3's own "Known gap" excludes brain-reply-driven confirms (`_handle_brain_confirm`/`_handle_brain_ask`); repeating one of those replays the text but cannot be answered. Disclosed in Risks, not hidden. |
| E6 (always an audible answer, never silence) | `render_unable("SILENCED"/"NOTHING_TO_REPEAT")`, Amendment 1 (D4 reversed: "Unable, silence." is spoken) | met |
| E7 (a line he never heard — suppressed by silence, dropped, abandoned — is never what gets repeated) | `_print`'s new `record_as_last_message` write | **contradicted** |

### Findings

1. **A line suppressed by silence can still become the thing "say again" hands back** — lens
   Purpose / Crew sense.
   - Assumption: recording `self.last_message` inside `_print` is safe to do unconditionally,
     because "say again" itself already refuses while silenced (`if self.silenced: ... "Unable,
     silence."`).
   - In the sim: `self.silenced` gates `speech_worker.enqueue`/`speech_client.push_speech` only
     (`_print`'s own docstring, `crew_console.py:8169-8178`) — `output`/console text, and by the
     plan's own text, `last_message`-recording, are untouched by it. Several ordinary callouts can
     be `_print`'d (and thus recorded as `last_message`) while silence is up, none of them
     audible.
   - The pilot would see: he silences Petrovich for the radio exchange, several callouts happen
     underneath, silence ends, and before anything new is said he says "say again" — and hears one
     of exactly those callouts read back to him, word for word, as if it had been "heard in full."
     That is precisely the case E7 and the Why ("nothing Petrovich reports is lost just because the
     pilot was busy — but also never a line he never heard at all") were written to exclude; `_print`
     itself even distinguishes this ("suppressed, not deferred... nothing backs up to be dumped once
     silence ends", `crew_console.py:8180-8185`) for the scheduler, but the new `last_message` write
     does not follow the same rule.
   - Grounded in: `crew_console.py:8169-8233` (silence gates push only), the plan's own
     `_print`/`record_as_last_message` description (plan.md "Affected files").
   - Suggests: gate the `last_message` write on `not self.silenced` too (or on the branch that
     actually attempts/succeeds the push), the same condition the speech push itself already uses.
2. **A dropped-by-overflow line is the same shape, lower odds** — lens World truth.
   - `SpeechWorker`'s bounded FIFO is drop-oldest-on-overflow (`speech_worker.py:16,113-120,235-277`).
     A line recorded as `last_message` can be the exact one later evicted from the queue before it
     plays — "dropped," E7's own named case — if the queue backs up after it was printed.
   - Grounded in: `_MAX_QUEUE_LEN = 64`, drop-oldest-on-overflow comment.
   - Suggests: same fix direction as Finding 1 covers most of this in practice (silence is the
     common, reachable path; overflow is rare per `body-layer/CLAUDE.md`'s own "ordinary callout
     traffic never comes close"), but worth a one-line Risks entry either way so it is not
     rediscovered as a surprise.

Both findings are about one thing: `last_message` should record what was actually delivered
toward the pilot's ears, not what `_print` merely attempted. The fix is local to the few lines the
plan already describes adding to `_print`; it does not change `_handle_say_again`, D1-D5, or any
test already on the checklist except widening
`test_say_again_while_silenced_is_unable_silence_and_does_not_end_silence` (or a new test) to also
assert that a routine line printed *during* silence is not later repeatable once silence ends.

Everything else traces cleanly: `[[BL-B158]]` is a genuine clean swap-in (the plan's own
"Second-order effect" section is correct that the dataclass shape leaves room for a
`finished_playing_sim` field without reshaping `_handle_say_again`, the confirm re-arm, or replay
ordering/urgency), and the brain-confirm gap D3 accepts is stated honestly — the plan says plainly
what happens (plain repeat, no re-armed window), not "not supported" or silence.

### Questions for the user

None — the E7 gap has one clear fix (gate the `last_message` write the same way the speech push
itself is already gated) and no tradeoff that needs your call. Recommend sending this back to
Architect as a required amendment before Implementer starts.
