# WB-B15 — Send a mark to Wingbrain

- [ ] **WB-B15 — Send a mark to Wingbrain**

On player ICS, Petrovich accepts “send mark <N> to <callsign/flight>” and
acknowledges “copy”. On the selected radio channel Petrovich says
“<recipient callsign>, <own callsign>, set mark <N>, snail <grid>”.
The addressed wingman stores the mark and reads back
“<recipient callsign>, mark <N>, snail <grid>”. When addressing the flight,
the first responding wingman reads back the mark and the remaining
wingmen acknowledge with their callsigns.

Wingbrains keep marks by their original numbers, with gaps allowed.
Marks 1, 5 and 6 can exist without marks 2, 3 or 4.

For “send mark 3 to flight”, Petrovich transmits “flight, one, set mark
3, snail Charlie Golf 5 3 1”. Two replies “two, mark 3, snail Charlie
Golf 5 3 1”, followed by “three” and “four”.

For “send mark 5 to dragonfly one two”, Petrovich transmits
“dragonfly one two, dragonfly one one, set mark 5, snail Charlie Golf
1 1 3”. Dragonfly One Two reads back its callsign, mark and grid.
