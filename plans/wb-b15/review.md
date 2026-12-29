# WB-B15 review

Reviewer · 79bb4863 · NEEDS REVISION

- **Required** · `body-layer/src/wingbrain/mark_radio.py` (`_address`) and `body-layer/src/wingbrain/radio_mark.py` (`MarkReport.from_wire`). Mark addressing assumes the player occupies slot One. A supported roster with the player in slot Two and active Wingbrains One and Three produces “Unable, unknown recipient” for both `1` and `dragonfly11`. Sending to Three or Flight speaks “One” as the sender, even with briefing callsign `Dragonfly12`. The manager admits the AI in slot One and the existing audio matcher and radio addressee allow slot One. Derive Petrovich’s generic flight number from the current roster, allow any addressed active Wingbrain including One and keep the named reply accurate. Add a non-leader roster regression while preserving both player-leading exchanges.

The shipped phrases parse with their intended mark numbers and explicit destinations. The ICS acknowledgement precedes the radio send. Mission and radio epoch, staged payload, recipient identity, tuning and completed playback gate storage and the ordered replies. The wire report carries the snail cell and preserves sparse mark numbers.

Independent checks at 79bb4863 passed 112 body-layer radio and mark tests, 103 adapter grammar and phonetics tests, and `git diff --check`. Reproduced the finding by deriving the active roster through `_wanted_members` and sending through `MarkRadio.prepare`. No live DCS check was agreed. Next action is implementation and independent re-review.
