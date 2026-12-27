# Chart calibration reference

Fit per terrain/tier and 1° latitude/longitude cell; split a cell into clipped pieces where the chart image is cut. Paper sheets group seam checks, not fits. Runtime loads accepted numeric JSON under `fits/`; local state contains user clicks and intermediate data. DCS imagery remains untracked.

## Procedure

Run from raster-chart-viewer/ with the offline fit dependencies installed and dcs_coords on PYTHONPATH. Replace placeholders with local paths, terrain, tier and URL.

1. Survey and calibrate: `python tools/fit_chart.py calibrate --watch --dcs-install <path> --terrain <terrain> --tier <tier> --state-dir state --server <url>`.
2. After evaluating every cell, assemble a candidate: `python tools/fit_chart.py build-fit --terrain <terrain> --tier <tier> --server <url> --dcs-version <version> --fit-id <id> --out candidate.json`.
3. Request independent navaid clicks: `python tools/fit_chart.py navaid-gate --push --dcs-install <path> --terrain <terrain> --tier <tier> --fit candidate.json --server <url>`.
4. Score and publish on a pass: `python tools/fit_chart.py navaid-gate --report --dcs-install <path> --terrain <terrain> --tier <tier> --fit candidate.json --server <url> --report-out gate-report.json --svg-out gate-report.svg`.
5. Desk-check overlays using `fit-points` and `tools/send_test_sheet.py --fit-check`; inspect graticule crossings and independent navaids on the actual chart.

## Acceptance

- Per-cell quality: median printed station error <= 50 m; at least 95% <= 150 m. Report maximum.
- Independent navaid gate (RC-4 U21): at least 12 stations over at least four cells/sheets, median <= 1000 m, every tap <= 2000 m. Reject consistent sheet shift: mean vector >= 500 m and >= 0.7 of mean miss. Source: `src/raster_chart_viewer/chartfit_solve.py`.
- Never use DCS airfield/runway positions to validate actual printed geography.
- Inspect close-ups of final fitted graticule; passing aggregate metrics alone is not sufficient.
- Commit accepted fits only. No raw image, decoded imagery, or local calibration state.

See `tools/fit_chart.py --help` and the RC-4 roadmap/research for current interfaces and evidence.
