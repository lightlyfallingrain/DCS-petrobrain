# RC-B10 — Use the minute ticks to take the paper's uneven stretch out of the chart fit

- [ ] **RC-B10 — Between two corners the fit spaces the ground evenly; the paper does not.** #status/open
  Filed 2026-12-14 from [[RC-4]] (`plans/hq-chart-layers/plan.md`, "U20 correction 6").

  On Syria 32m every printed minute tick was compared with the finished fit: 55 m typical, 90%
  within about 210 m, and 1% beyond about 550 m. What is left varies smoothly along a line (for
  example +13 px, then -15 px, along 36N between 40E and 41E), so it is stretch, not misread lines.

  The ticks are already read at borders and cuts (`tools/graticule.py`, `read_ticks`). Reading them
  along every side and letting `EdgeCurve` carry the spacing would remove most of it; the half-degree
  lines inside the cells could do the same for the middle. Worth doing only if marks turn out to sit
  visibly wrong in use: 210 m is under 7 px on this chart.
