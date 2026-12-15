# Mi-24 wing lift and tail rotor share by speed (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. External data the user found on the DCS forums and pasted into
the session on 2026-12-06. Provenance: a forum post citing "first hand sources" (wing lift 25 % of weight), the
author's translation of the Mi-24 aerodynamic manual, and a Polish rotor-head force study. **Not verified against
DCS**; treated as a real-aircraft reference that the DCS flight model may or may not follow.

## The data, as pasted

| Speed | Wing force | Wing share of lift | Tail rotor (left force / main rotor vertical) |
|---|---|---|---|
| 140 km/h | 500 kg | 6 to 4.3 % | 3.6 % |
| 260 km/h | 2000 kg | 23.5 to 17.4 % | 5.2 % |
| 300 km/h | 2170 kg | 25.5 to 18.8 % | 7 % |

The range in share is empty to maximum take-off weight at the same angle of attack.

## Against what the one law measured (BL-B154 cards 3 and 4)

Lift lost per 1 m/s of vertical speed (`lift_per_vs`, fitted by `replay_one_law.py`):

| Speed | Measured | Source |
|---|---|---|
| 150 km/h | 0.42, 0.43 | card 4, 100 m up and down |
| 200 km/h | 0.42 to 0.67 (0.50 typical) | cards 2, 3 |
| 250 km/h | 0.57 to 0.97 (0.8 typical on descents) | cards 3, 4 |

The rise with speed fits a wing: a climb or descent at `vs` changes the wing's angle of attack by about `vs / V`,
and the wing's lift slope grows with `V^2`, so the wing's part of `lift_per_vs` grows about with `V`. A rough
size (assumed wing angle of attack about 5 deg, aircraft about 10 500 kg; **both assumptions**): about 0.14 m/s^2
per m/s at 140 km/h and about 0.30 at 260 km/h from the wing alone, on top of the rotor's part. That is the same
order as the measured rise from 0.42 (150) to about 0.8 (250).

The tail rotor's share rising with speed (3.6 % to 7 %) has the same direction as the pedal per collective raise
the one law measured (D5-4: 0.40 at 200 km/h, 0.50 at 250 km/h).

Also implied, not measured: pushing the nose down for a speed-up lowers the wing's angle of attack, so at speed a
speed-up costs wing lift the collective has to replace.
