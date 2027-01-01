# Cockpit masks from snap-view screenshots (Mi-8, SA342, Ka-50)

Context: Petrobrain is a single-player DCS World video-game add-on; no real hardware.

## Method

- Input: DCS default-FOV screenshots per seat at az 0/±45/±90, pitch 0/+30 (SA342 also -30/+60/+90).
  Ka-50 angles are approximate (no snap views). Screenshots are local only (`win-mac-sync` is ignored).
- FOV fixed by stitching: 70 deg vertical (102.6 deg horizontal) joins views without seams.
- `tools/cockpit_pano.py` reprojects all views of a seat into one az/el panorama with a 10 deg grid.
  Limits read by eye: window glass vs airframe; ignoring frames, bars, levers, rotors, crew bodies.
- Mi-8 and Ka-50 have poor downward visibility: the airframe edge is inside the -35 deg
  coverage, so their bottom values are real limits. Rear cutoff is 110 deg (owner rule).
- An earlier screenshot estimate of the Mi-24P mask was wrong by 2x (see `cockpit_mask.py`).
  Retune from a fresh in-cockpit measurement when precision matters.

## Result: side-by-side seats are not left/right symmetric

The pilot sees the copilot's panel and seat on the cross-cab side, so `OcclusionMask` carries an
optional `left` mask for negative azimuth (top-level tables = right side). Wired in
`cockpit_mask.py` for Mi-8MT, SA342M/L/Minigun/Mistral and Ka-50/Ka-50_3. Wingbrain uses one combined mask per
wingman type (`wingbrain_mask_for`): each side from the seat that looks out that side (Mi-8: pilot
left + copilot right; SA342: pilot right + copilot left); Ka-50 as is. Types without a mask:
Mi-2x/Mi-3x -> Mi-24P copilot, Mi-8x/Mi-1x -> Mi-8, anything else (NATO) -> SA342.
Bottom = `(|az| deg, depression deg, + down)`; top = `(|az| deg, elevation deg, + up)`.
Left = negative az, right = positive az.

| Station | Side | Bottom | Top | Cutoff |
|---|---|---|---|---|
| Mi-8 pilot (left seat) | L | (0,5) (20,7) (30,15) (45,26) (60,30) (110,30) | (0,33) (110,34) | 110 |
| | R | (0,5) (20,10) (40,12) (55,0) (80,-8) | (0,33) (40,27) (60,25) (80,22) | 80 |
| Mi-8 copilot (right seat) | R | (0,3) (22,12) (45,25) (90,30) (110,30) | (0,35) (50,37) (110,37) | 110 |
| | L | (0,3) (25,12) (40,15) (55,0) (80,-8) | (0,35) (20,27) (60,24) (80,22) | 80 |
| SA342 pilot (right seat) | R | (0,3) (15,3) (22,50) (110,50) | (0,62) (25,60) (47,55) (68,50) (110,45) | 110 |
| | L | (0,3) (35,3) (45,-2) (65,-2) (70,28) (110,30) | (0,62) (25,58) (45,56) (65,45) (70,27) (110,27) | 110 |
| SA342 copilot (left seat) | L | (0,4) (7,4) (12,38) (110,42) | (0,62) (110,62) | 110 |
| | R | (0,4) (42,4) (50,28) (110,30) | (0,63) (15,60) (30,42) (50,35) (110,30) | 110 |
| Ka-50 (single seat) | L | (0,3) (25,10) (40,22) (60,28) (110,25) | (0,31) (35,40) (45,48) (60,50) (110,48) | 110 |
| | R | (0,3) (25,10) (50,13) (90,12) (100,-10) (110,-14) | (0,31) (35,38) (50,42) (75,45) (110,38) | 110 |

## Uncertainty

- SA342 bottom of 50 deg (pilot right) and 42 deg (copilot left): the canopy bubble runs past the
  coverage edge (-65 deg); values bounded by door rail and seat cushion.
- SA342 top above +60 deg: overhead glazing exists, not modelled.
- Mi-8 cross-cab cutoff 80 deg: set by the bulkhead behind the other seat; crew body ignored.
- Ka-50 right side: placard panel from 95 deg blocks below +14 deg elevation.
