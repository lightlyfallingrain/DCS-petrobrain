# Camera blink test

DCS World video game add-on: simulated aircraft only. Probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md`, use case A.

**Outcome: route dropped.** The view can be switched outside and back by script, but the flicker is too visible even at
the shortest setting (pilot's report).

**Question:** can a script turn the player's view away for a few frames, capture that picture and put the view back, and
how visible is it to the player?

Earlier, `2026-09-11-petrovich-detection-readout.md` rejected moving the player's view to steer Petrovich. This test only
asks whether a blink is short enough to go unnoticed; the same objection applies if it is not.

**Changes:** one hook in Saved Games. The DCS installation is not touched. Single-player only.

## Round 1 result (2026-12-28, Mi-24P, airborne)

- **`LoSetCameraPosition` does nothing in the F1 cockpit view.** Called every frame for 2 s, the camera stayed 90° off
  the requested view, and all six screenshots show the normal cockpit.
- `LoForceCamera` exists but was **not tested**: `LoCreateCameraRequest` returned nothing and the test stopped there.
- A screenshot alone cost one long frame of 208 ms the first time and about 30 ms afterwards; normal maximum 11 to 14 ms.

## Round 2

| Stage | How | View turned 90° left, 3 m out |
|---|---|---|
| FREE, FREE1, 2, 4, 8 | command 16 (F11 free camera), `LoSetCameraPosition`, command 7 (F1) | 2 s; 1, 2, 4, 8 frames |
| FORCE, FORCE4 | `LoForceCamera` with our own request, 10° field of view, command 7 (F1) | 2 s; 4 frames |

The hold counts from the frame the camera reports the turned view. The screenshot is requested in that same frame.
`LoForceCamera` is marked "not enabled yet for general public release" in ED's `Export.lua`.

### Round 2 result (2026-12-28, Mi-24P, two runs, the second stopped after FREE2)

- **Works in principle:** the free camera reached the requested direction after 1 to 2 frames, within 5 cm in all but
  one case, and F1 usually brought the cockpit back within 2 frames at the same head position.
- **Too visible:** the shortest complete switch took 62 ms (hold of 1 frame), the 8 frame one 106 ms.
- **Pictures unreliable:** 3 of 8 screenshots show the outside view (FREE, FREE4, FREE8). One shows the cockpit interior
  from a wrong position, four the normal cockpit, one of those although the view was held for 2 s.
- **Return unreliable:** after FREE1 and FREE2 of the first run the view was not back when the measurement ended.
- **`LoForceCamera`:** never reached the requested view in 90 frames; no zoomed picture.

## Run

1. Quit DCS. `python3 blink_test.py install`
2. Single-player, daylight, F1 cockpit view, parked or in a steady hover, head still. Follow the on-screen stages (about 2 minutes).
3. Quit DCS, `python3 blink_test.py restore`.

Evidence, both in Saved Games: `Logs/dcs.log` (`PetrobrainBlinkTest`) and `ScreenShots/petrobrain-blink-test-*` (round 2: `-r2-`).
