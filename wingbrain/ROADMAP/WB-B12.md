# WB-B12 — Visual contact and rejoin for Wingbrain formation flight

- [ ] **WB-B12 — Visual contact and rejoin for Wingbrain formation flight**

Continue after WB-B11. Require a wingman to see the aircraft it is following
before flying formation with it or completing a rejoin.

If the wingman cannot see its lead, it first turns toward the lead's
expected location to acquire visual contact. Once it sees the lead, it
resumes formation flight or the normal rejoin. If it still cannot see the
lead, it requests the lead's location over the radio.

- If aircraft 4 is following aircraft 3, aircraft 3 replies with its
  location. Aircraft 4 acknowledges and flies toward the reported location.
- If aircraft 2 or 3 is following the player, or aircraft 4 has lost
  aircraft 3 and falls back to the player as lead, Petrovich replies with
  the player's location. The requesting aircraft acknowledges and flies
  toward it.

Allow a waypoint or mark to be designated as a rejoin point. When an
aircraft or element finishes its task and is out of formation because its
lead is out of range, it flies to the designated point and orbits there
until the lead arrives or commands a rejoin at the lead's current location.
