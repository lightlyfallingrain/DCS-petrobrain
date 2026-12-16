# MI-B7 — player questions can be switched off (`--no-questions`) until something consumes the answers

- [x] **MI-B7 — give the MI player questions a consumer; until then `--no-questions` skips them.**
  #status/done · filed 2026-12-08 · closed 2026-12-16 by `[[BL-B12]]`

  User, 2026-12-08: *"Temporarily disable the questions until a consumer is built."* Asked after
  checking what the answers feed. They are folded into MI's own reading:
  - the ownship identifier;
  - confirming or rejecting the low-confidence narrative;
  - the territory colour legend.

  None of that reaches anything downstream:
  - body-layer reads only `route`/`phases`/`theatre` (`belief/mission_phase.py`);
  - the LAN brief page reads the pre-answer narrative from `understanding.json`;
  - the console printout only echoes the answers.

  The questions cost the pilot time and change nothing.

  Switched off on demand, not by default (user, same day: *"Better solution: command line arg to
  disable questions."*): `--no-questions` on the MI service (`python -m service`, so also
  `run-scripts/run-mission-interpreter.sh --no-questions`) and on the `player_intent.main` CLI,
  reaching `interpret(..., ask_questions=False)`. Detection, console and legend join are intact;
  without answers territory keeps `legend=None`.

  **Done when** one of these is built, and turn on only the questions it needs:
  - Petrovich uses the territory legend (which side holds which ground — the likeliest consumer);
  - the brief page honours a rejected or confirmed summary;
  - something reads the ownship answer.

  **Done 2026-12-16 by `[[BL-B12]]`** (first batch, `plans/bl-b12-iff/`): the user retired the
  console instead (*"all interaction is to be via briefing page"*). The ownship and summary
  questions were dropped; the legend question became a brief-page row per drawn colour whose answer
  Petrovich uses (enemy area / known enemy / friendly / neutral). `--no-questions` is gone with the
  console. Next-milestone check: changes nothing else downstream.
