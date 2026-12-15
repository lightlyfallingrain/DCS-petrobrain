# RC-B12 — The paper's roads do not sit on the paper's own grid: slide each sheet to DCS's roads

- [>] **RC-B12 — Over southern Lebanon the chart prints its roads about 350 m north of where its own
  lat-lon grid puts them; take such a slide out per sheet.** #status/deferred
  Filed 2026-12-14 from [[RC-4]].

  **Measured on Syria 32m** by laying DCS's own road network (`roads/Syria.routes`, read with
  `world-model/src/roadnet`) over the chart through the finished fit and finding the slide that best
  matches the printed roads, per half-degree square: 143 squares have roads on both, 69 match
  clearly. Median slide 200 m, 90% within 480 m. The printed minute ticks in the same cells are on
  the fit, so the fit follows the paper's grid and the difference is in the printing or the sheet's
  datum.

  It hangs together by area: 33N to 34.5N, 35E to 36E is 260-380 m north almost everywhere, with little
  east-west. Cyprus, southern Turkey and Israel are mostly 200 m or less. Desert squares have too few
  roads to tell; the largest values there (over 800 m) are single roads matched to the wrong one.

  **What it would take:** one slide per paper sheet, from the squares that match clearly, none where
  too few do. **The catch:** the fit then no longer agrees with the chart's printed grid there,
  which is what the desk check and the navaid check judge by. A choice for the user.

  **Declined by the user, 2026-12-14**, shown the picture of both: *"do not do anything about the
  roads"*. Kept for the measurement; do not start it without being asked.
