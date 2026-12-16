"""The MI pipeline entry point (`main.interpret`) and its CLI.

The MI-5 player-question console (`questions.py`/`console.py`) was retired
by BL-B12 (user, 2026-12-16: *"all interaction is to be via briefing
page"*); the pilot's answers now come through the brief page's questions
box (`service.areas`). `MissionUnderstanding.player_intent` stays in the
schema, empty, so stored readings keep their shape.
"""

from __future__ import annotations
