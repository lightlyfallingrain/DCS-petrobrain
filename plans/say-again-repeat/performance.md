### Performance Review

Batch: BL-B157 "say again" repeat, single-stage build · origin/main..54dd3a8ce8cf313aa100614f355d23a4d2cb96b8

### Findings

#### `CrewConsole._print` — `last_message` recording
- **Location:** `body-layer/src/belief/crew_console.py:8449-8460` (the new recording block
  guarding `self.last_message = LastSpokenMessage(...)`), inside `_print`.
- **Frequency:** per spoken *message* (one `_print` call = one logical reply/callout/report),
  not per poll tick and not per line within a message. `_print` is already the project's single
  speech funnel — this is the only hot path touched by this change, and it was already a hot
  path before BL-B157.
- **Added cost per call:** one short-circuited boolean chain
  (`record_as_last_message and lines and (not self.silenced or override_silence) and lines !=
  [render_say_again().text]`), then — only when all four hold — one `list(lines)` copy and one
  frozen-dataclass construction (`LastSpokenMessage`, `slots=True`). `lines` is a single
  message's line batch (observed sizes: 1 line for a readback/confirm, up to a handful for
  `report_all`'s multi-contact report). `render_say_again()` builds one small `OutgoingSpeech`
  dataclass from a fixed string literal — no formatting, no I/O.
- **Risk:** none credible. The copy and allocation are O(lines-per-message), bounded by how much
  text one spoken reply contains (never more than a few dozen characters × a handful of lines),
  and happen once per message rather than once per line or once per poll. This is exactly the
  "small bounded allocation on an already-existing event-driven path" shape the project accepts
  elsewhere (e.g. `mentions` recording in the same method, already present before this change).
- **Action:** MONITOR (no action needed; noted only because it is a new allocation on a named hot
  path).

#### `self.last_message` storage
- **Location:** `CrewConsole.last_message: LastSpokenMessage | None` field
  (`crew_console.py`, beside `_referent_memory`).
- **Risk:** none — this is a single-slot reference, overwritten (not appended) on every eligible
  `_print` call. No list/dict that grows across the mission's lifetime; the old `LastSpokenMessage`
  becomes garbage the moment a new one is recorded. `reset_for_new_mission` resets it to `None`
  like every other non-pass-through field.
- **Action:** NOW — none required; confirmed bounded by inspection, no mitigation needed.

#### `_handle_say_again`
- **Location:** `crew_console.py:4091` (new method), dispatched from `handle_command`'s early
  branch before the per-command reset/silence-ending preamble.
- **Frequency:** per "say again"/"repeat" voice command — strictly rarer than the messages it
  replays, since it fires only on an explicit pilot utterance, not per poll.
- **Work done:** a dict-template lookup (`render_unable`), a `replace()` on a `PendingConfirmation`
  (D3's confirm re-arm, only when `last.confirm is not None`), and a `list(last.lines)` copy
  before re-entering the ordinary `_print` path. All O(1) relative to message size; no iteration
  over contacts, tasks, or mission memory.
- **Risk:** none.
- **Action:** NOW — none required.

#### `belief/speech.py` — two new `_UNABLE_TEMPLATES` entries
- **Location:** `speech.py:559-570` (`"SILENCED"`, `"NOTHING_TO_REPEAT"`).
- **Risk:** none — two more entries in an already-fixed-size dict, looked up once per unable
  reply.
- **Action:** NOW — none required.

### Verdict

APPROVED
