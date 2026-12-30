# WM-B18 — a settlement polygon named "Ozurgeti" sits next to Kobuleti — OBSOLETE

**Closed as obsolete 2026-12-30 (user):** settlements now come from gathered DCS building positions (WM-M14); the OSM import drops OSM settlements (`gather/osm_import.py`), so the mis-placed polygon exists only in old full-built Caucasus stores.

- [x] **WM-B18 — Caucasus: OSM settlement polygon labelled "Ozurgeti" (town, 22.6 km²) lies ~6 km
  east-north-east of Kobuleti airfield, ~20 km from the real town.** #status/done · filed
  2026-12-08 from the Ka-50 "Convoy Hunt" brief (`docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`)

  `describe_position` at DCS x −315961, z 641100 (Convoy Hunt WP1) returned `nearest_settlement`
  "Ozurgeti", subtype `town`, `area_m2` 22,638,435, 108 m away. The same point's
  `named_places_within_radius` lists a "Village Ozurgeti" at 4.4 km, so the polygon may be a real
  OSM area mis-assembled or mis-named (a multipolygon relation taking the wrong `name`, or an admin
  area classified as `settlement`). A second point (x −331621, z 634366) got "Kobuleti" `town`,
  39 km², 1.7 km away, 13 km south of the airfield: check that polygon too.

  Why it matters to the pilot: waypoint labels on the mission brief (and anything Petrovich says
  about "near <town>") name a town that is not there. Mission-interpreter's 400 m label rule
  limits the damage but does not remove it.

  First step: export the two polygons (`tools/export_geojson.py`), look at their OSM ids and tags.
