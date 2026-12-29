# WB-B11 — Wingbrain formation flight

- [ ] **WB-B11 — Wingbrain formation flight**

Build Wingbrain-controlled formation flight as an alternative to native DCS
AI formation flight. Test both before deciding which to use and whether
different situations call for different controllers.

Reuse the formations supported by WB-B3. Research wingman slot positions
for those formations where existing data is insufficient. Support normal,
tight and spread spacing by changing the distances between aircraft.

- Aircraft 2 follows aircraft 1.
- Aircraft 3 follows aircraft 1 with the offset needed to leave room for
  aircraft 2 in the selected formation.
- Aircraft 4 follows aircraft 3.

Start with the detached second element. When the element is sent away from
flight lead, aircraft 4 flies formation with aircraft 3.

WB-B12 continues this work with visual contact and rejoin behavior.
