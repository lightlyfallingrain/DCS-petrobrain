# MI-B8 — navaid MGRS on the brief page: match theatre beacons by frequency

- [ ] **MI-B8 — fill the brief page's Navaids MGRS column for theatre beacons.** #status/open ·
  filed 2026-12-09

  User, 2026-12-09: *"format navaids into table | name (wrapped) | frequency | MGRS |"*. The table
  is built (branch `feature/mi-brief-comms-format`), MGRS shows "—" for now. The user chose
  *"Table now, MGRS later"*.

  Where positions can come from:
  - **Theatre beacons**: world-model already holds them (`beacons.lua`, kind `navaid`, with
    `frequency` in Hz). The model writes its own names ("NDB Al Hanadi"), not DCS's ("LATAKIA"
    HOMER, 414 kHz), so a name lookup misses. Needs a world-model query by frequency (and kind/area),
    which world-model's API does not have yet.
  - **Designer-added beacons**: not in the `.miz` when the mission loads its triggers from an
    encrypted campaign library (Mi-24P Outpost: empty `trig`, `ext_loader`). No position to read.
    User: *"ignore the campaign file then, MI does not need to load it which is simpler"*. These stay
    "—".

  **Done when** a theatre NDB/marker named in the briefing text shows its MGRS, matched by
  frequency, and an unmatched one still shows "—".
