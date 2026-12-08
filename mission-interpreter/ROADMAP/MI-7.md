# MI-7 — Mission reading from the briefing

- [x] **MI-7 — Mission reading from the briefing: the pilot's printed brief and Petrovich's mission
  data, both limited to what the player's own side knows.** #status/done #needs-flight Opened
  2026-12-07 from the first live run of BL-15 Stage 2's briefing autostart, merged 2026-12-07.
  Branch `feature/mi-briefing-reading` (merge commit `157e7ee7`; root `ROADMAP.md`'s status row for this
  subproject). Plan `plans/mi-briefing-reading/plan.md`; explore notes and the user's own briefing
  layout in `plans/mi-briefing-reading/explore-notes.md`; goal check `alignment.md`; plan check
  `plan-alignment.md`; implementation log `implementation.md`; reviews
  `review-stages1-4.md`/`review-stages5-7.md` (both APPROVED after one required-fix round each);
  `performance-review.md`/`security-deep-analysis.md` (both APPROVED); `dod-check.md` (PASSED).

  **Built, all seven planned stages**: facts come from the mission file by code — date and time,
  weather, loadout, radio presets, nav table in true courses, bullseye, own-side flights and their
  waypoints (carried, not yet rendered). The model only turns the author's own side's prose into the
  brief's narrative sections. Hidden and late-activation units never give a position; their types
  feed a per-side unit-type prior (body-layer's own `op_class` vocabulary, copied and pinned both
  ways) for future identification. Mission drawings carry real outline geometry, joined to the
  pilot's own legend answer by fill colour. The map legend is asked of the pilot, not "is that a
  real threat?". Fog of war for visible enemy/neutral units (Stage 8) stays deliberately deferred —
  not part of this milestone.

  Also removed a defect that was on `main`: `filter/threat_signals.py` reported the player's own
  side's hidden units as threats (Flaming Aleppo: armor "near Abu adh-Dhuhour Air Base", the
  player's own home base). Deleted, not patched — the whole mechanism (coarse position-bearing
  threat hints feeding a confidence question the pilot cannot answer) is gone.

  **#needs-flight**: acceptance is live-only (needs the user's Mac/Ollama + a DCS mission start),
  not available to the agent that ran DoD. Test card:
  `docs/acceptance/2026-12-07-mi7-briefing-reading-card.md`, published as an artifact:
  https://claude.ai/artifact/NQKitRSRpEc8GDf3jxpRks. Branch to test: `main` (merged). Clears when a
  real sortie confirms the card's checks; until then this tag stays.

  **Live-testing fixes, 2026-12-07/08** (branch `fix/briefing-give-up-timer`, same sortie that flew
  this card): the printed brief gained weapon names with pylon numbers and units on cloud
  base/wind (no 8000 m wind line), radio presets numbered per-aircraft from 0 (cockpit numbering,
  not the mission file's), the legend question names the colour in plain words and gives the
  area's MGRS, and group names were dropped from world-model name-search (callsigns are not place
  names, and the search cost ~286 s/mission before this fix). Reviewed/perf/security APPROVED;
  detail in `plans/briefing-give-up-timer/dod-check.md`. Acceptance card (shared with BL-15's own
  `#needs-flight` note): https://claude.ai/artifact/H87QFK4dgLxFPR6rxBVBcE.

  **What does not travel yet, by design**: `type_prior`/`territory`/`friendly_flights` exist as
  stable, versioned, transported fields on `RuntimeMissionUnderstanding` — no `belief/` consumer,
  no identification logic, reads them yet. body-layer's `perception.object_model.profile_for` has
  **no distinct `op_class` row for any aircraft type** today, so `type_prior`'s own-side/enemy-side
  aircraft rows carry no real identification signal until that table grows — a precondition for
  whichever future plan designs the consumer, not a defect in this one.
