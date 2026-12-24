"""Wingbrains: one per AI wingman in the player's flight (WB-2,
`plans/wb-2-lifecycle/plan.md`).

`manager.py` reads the flight roster and starts and stops wingbrains with the
mission; `wingbrain.py` is one wingbrain and its wingman's state. They run in
body-layer's process, on the crew poll thread, and share nothing mutable with
Petrovich or with each other."""
