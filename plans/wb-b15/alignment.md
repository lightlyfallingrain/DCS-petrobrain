## Goal check

Goal Aligner · bda1a7eb · ALIGNED

The player can give wingmen a numbered map reference even when nobody has seen a contact there. A spoken readback confirms which recipient received which mark.

### Accepted expectations

- E1. On ICS, “send mark N to flight” or “send mark N to <callsign>” tells Petrovich to share the existing mark. Petrovich acknowledges “copy” on ICS.
- E2. Petrovich transmits the recipient, his own callsign, “set mark N” and the spoken snail reference on the radio. The flight example uses “flight, one”. The individual example uses “Dragonfly one two, Dragonfly one one”.
- E3. For the flight, Two reads back its callsign, mark number and identical snail reference. Three and Four follow in order with their callsigns alone. For an individual, only the addressed wingman reads back the full message with its own callsign.
- E4. Each recipient retains the numbered mark independently. A wingman can hold 1, 5 and 6 with gaps. An unrelated wingman gains no mark from a directed exchange.

### Evidence and inferred expectations

WB-12 and CrewConsole.share_wingman_contact describe a contact exchange. E1 requires a standalone mark even with no selected target. The rules reference distinguishes a spoken callsign from a resolved recipient. E2–E4 imply that unavailable marks, unresolved addresses and failed radio delivery cannot produce a false readback or update an unintended wingman. Wingbrain's existing readback convention gives the first responding recipient the full line. A repeated transmission of the same number should leave one entry for it. Mission-local knowledge and the communicated snail precision should bound what each recipient knows.

No unresolved user decision. Next, design the exchange and verify the two examples through the spoken-command and radio paths, including sparse recipient state.
