# AC-9 Gazelle completion check

**DoD · PASSED · 1d5b8cbf14812fa1968393ef64b9a50f80e260ba**

- Aircraft, audio and body format, lint, types and collection passed. Their targeted tests passed 64, 184 and 64 respectively. Full suites passed 2,785 aircraft tests (6 skipped, 12 expected failures), 1,202 audio tests (2 skipped) and 5,522 body tests (1 skipped, 4 expected failures). All 10 radio service tests passed. Lua 5.1 syntax, decision ledger and Git whitespace checks passed.
- U1 was verified through the Export loader with simulated DCS data and a composed loopback using the collector, capture loop, body hold gate, radio worker, radio service and playback API with stub hardware and sound endpoints. Reversed seat bindings selected the correct channel, routine speech held and released, crew playback worked before the first press, and flight check-ins received a reply. Focus loss during the recording tail discarded the clip, and disconnect revoked capture and playback. Mi-8 and Mi-24P regressions passed.
- U2 was verified with the owner's supplied profile read-only (intercom button 1, radio button 2) and synthetic button 32, ambiguity, boundary and continuity tests. The collector and capture CLI help expose the documented setup. Both independent reviews are approved for the same production tree.
- Native Windows joystick and VR focus behavior, live seat transitions, pause behavior and audible in-game speech remain unverified. No live acceptance check was agreed for this merge. AC-9 is ready for closure on integration, with BL-22's flight controls and Ka-50 outside this batch.

Next action is integration into main.
