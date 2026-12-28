# WB-B9 — Four-ship steering probe

One successful air-start sortie in Syria on 2026-12-28, DCS 2.9.32.30490.
Four Mi-24Ps shared one group, with the player in slot 1. Evidence comes
from the pilot's observations and the `WingbrainFourShipProbe` lines in
`dcs.log`. [Probe hook](probes/petrobrain-wingman-four-ship-probe-hook.lua)

| Model time | Observation |
| --- | --- |
| 10 s | Census passed with Three as the target. All four aircraft retained group ID 13 throughout the samples. |
| 30 s | The hook assigned Three a waypoint 3 km away, 60° right of lead's course. Three turned and flew toward it. Two and Four stayed near lead during the departure. |
| 75 s | The hook called `resetTask` on Three. Three began its return, and the pilot observed it rejoin. The closest sampled point to the waypoint was 257 m, at 82.1 s, after task release. |
| 74–120 s | Four was 123 m from lead just before release. It turned out after release and reached 3.1 km from lead by 120 s. |
| 156.2 s | At the last sample, Three was 675 m from lead. Four was 840 m from Three and 1.38 km from lead. |

The probe issued both controller calls to Three alone. Four's track curved
toward Three and closed the distance after the turn. This is consistent
with DCS formation AI attempting to join Three. The probe sampled motion
and group IDs, so Four's assigned formation reference and any eventual
settled formation remain unverified. Only the Three-target configuration
was flown.

The first attempt ended at the census with `wrong player group`. The
successful run used the required group name `WB-B9-PROBE` and unit names
`WB-B9-1` through `WB-B9-4`.

[WB-B9 roadmap entry](../ROADMAP/WB-B9.md)
