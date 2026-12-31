# WB-B11 — Wingbrain formation flight

- [~] **WB-B11 — Wingbrain formation flight**

Mode 1 uses Wingbrain guidance and is verified offline in a
player-led four-ship. Two and Three track slots relative to One. Three
leaves room for Two. Four tracks Three during assembled flight and when
the second element detaches. The controller supports the WB-B3 formation
names for each aircraft category, with tight, normal and spread spacing.
Say “Flight, formation wedge” to assign slots to the wingmen who receive
the call on your frequency. Slot distances are documented estimates.

[Lua wingman rules](../../body-layer/config/rules/API.md#wingmen) can select a
preset, assign an individual slot or lead aircraft, detach and rejoin. An
explicit lead or slot uses Wingbrain guidance for that member.

Mode 2 uses native DCS formation and remains available for comparison. Use the same
mission and steering orders in both modes and compare slot error,
separation during turns, and rejoin behavior before choosing a default.
See the [DCS comparison procedure](../../body-layer/RUN.md#compare-formation-controllers-in-dcs).

WB-B12 continues this work with visual contact and rejoin behavior.
