"""The MI pipeline entry point (`main.interpret`) and its CLI.

There is no player-question console: all interaction is via the brief
page, the pilot's answers coming through its questions box
(`service.areas`). `MissionUnderstanding.player_intent` stays in the
schema, empty, so stored readings keep their shape.
"""

from __future__ import annotations
