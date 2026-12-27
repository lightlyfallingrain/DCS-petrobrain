# Sight image filter test

DCS World video game add-on: simulated units only. Offline probe, not pipeline code.
Background: `../../2026-12-27-shkval-tv-camera-and-image-export.md`, use case A.

**Question:** can edge, contrast and colour filters find units in a DCS picture, or confirm one at an expected position?

**Answer (2026-12-27):** confirming looks workable; searching a whole picture with trees does not.

| Picture (2000x1125, owner's screenshots) | Units, picked by eye | Role |
|---|---|---|
| `9k113-wide.webp`, trees and buildings | 14 | Filters adjusted here; sets the pass marks |
| `9k113-narrow.webp`, same scene | 5 | Unchanged filters and pass marks |
| `desert.webp`, operator seat, flat sand | 9 | Easy case |

## Results

Confirm = best score within 8 px of the unit is over the pass mark. Random = empty spots that also pass.
Search = false alarms ranked above the last unit found.

| Filter | Wide: confirm / random / search | Narrow | Desert |
|---|---|---|---|
| Combined (edge, contrast, colour) | 10/14, 23.1%, 648 | 5/5, 16.2%, 110 | 9/9, 6.2%, 0 |
| Combined, isolated | 10/14, 5.4%, 659 | 5/5, 5.6%, 27 | 9/9, 1.8%, 0 |
| **Small dark, isolated** | **10/14, 2.6%, 408** | **5/5, 3.8%, 15** | **9/9, 0.7%, 0** |

- "Isolated" divides by the score of the surroundings (ring of 10 to 22 px). It is the step that makes trees manageable.
- The strongest false alarms are trees, their shadows, buildings and striped towers, not open grass.
- Colour alone is weak. Units 2 to 3 px across are lost by every filter.
- Sight markings and cockpit parts must be masked: they score like units.

## Limits

- Three pictures, two scenes, one light and weather each. The unit list is by eye, not from the mission.
- The wide 10/14 is by construction (the pass mark is the 10th best unit); only narrow and desert test it.
- The narrow picture shows the same scene as the one used for adjusting, with mostly different units.
- The pictures were scaled down and compressed.
- In the desert picture three specks, probably soldiers, are not in the unit list.
- The filters find what stands out, not what is a vehicle.

## Run

`world-model/.venv/bin/python aircraft-layer/research/probes/sight-image-filters/filter_test.py [output folder]`
(the folder receives pictures with the 30 strongest detections marked).
