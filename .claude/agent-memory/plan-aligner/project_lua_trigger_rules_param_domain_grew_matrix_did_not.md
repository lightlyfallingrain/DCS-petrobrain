---
name: lua-trigger-rules-param-domain-grew-matrix-did-not
description: Lua trigger rules plan review, U8 added mode 2 to param.flying() and a new param.flight_mode(), but Stage 3's offline dry-run matrix still enumerated the old two-value domain — when an amendment widens a param's value set, grep every enumerator of it (dry-run matrices, test grids, rule conditions).
metadata:
  type: project
---

`plans/lua-trigger-rules/plan.md` (2026-12-15). The plan-review correction U8 changed
`param.flying()` from "Petrovich only in mode 1" to "mode 1 or mode 2", and added
`param.flight_mode()` = 1/2/nil. Stage 3's `check_rules.py` dry-run still read
`player_seat × flying` (4 combinations), so a handler branching on `flight_mode() == 2` would never
run offline (E8 partly met).

Same amendment also moved a Stage 4 rule's behaviour silently: `seat-pilot`'s
`if flying() == "player"` now skips stops-on in mode 2, where today's table turns them on — and
`controls-to-petrovich` never fires on entering mode 2, so nothing had turned them off. Asked as
Q-P1 rather than stated, since whether the AI overlay cares about the stops is not known.

**How to apply:** when an amendment widens or redefines a param's domain, list every place that
enumerates or branches on it — offline check matrices, test grids, the plan's own shipped rule
content — and check each against the new domain. Same family as
[[bl16-lv1-amendment-rpm-correction-not-backpropagated]].
