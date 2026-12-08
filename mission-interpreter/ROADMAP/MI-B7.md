# MI-B7 — player questions are switched off until something consumes the answers

- [ ] **MI-B7 — turn the MI player questions back on once a consumer reads the answers.**
  #status/open · filed 2026-12-08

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

  Switched off by `player_intent.main.ASK_PLAYER_QUESTIONS = False` (`interpret(...,
  ask_questions=...)`). The detection, console and legend join are intact, and the territory keeps
  `legend=None`.

  **Re-enable when** one of these is built, and turn on only the questions it needs:
  - Petrovich uses the territory legend (which side holds which ground — the likeliest consumer);
  - the brief page honours a rejected or confirmed summary;
  - something reads the ownship answer.
