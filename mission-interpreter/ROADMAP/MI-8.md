# MI-8 — The pilot's brief as a LAN page

- [x] **MI-8 — The pilot's brief as a LAN page: a condensed, relevance-filtered brief beside the
  mission's own briefing images, served by the MI service the way the chart viewer serves its
  charts.** #status/done #needs-flight Opened 2026-12-08 from `/explore the prose section and what
  is relevant in briefing`, after a story-heavy CSAR mission's MI-7 brief came out padded with
  world news and missing the actual task. Branch `feature/mi-brief-prose` (based on
  `fix/briefing-give-up-timer`). Explore notes, with every decision in the user's words:
  `plans/mi-brief-prose/explore-notes.md`. Accepted mock:
  https://claude.ai/artifact/Pk97KEb4XkgH7A8rGd9X7k (mock 9).

  In short: only story relevant to the task; comms and NDBs from the text in their own blocks;
  "file over prose"; task from the text, else the editor setting; threat as believable
  intelligence categories (no exact types, no counts); only relevant allied flights, labelled by
  editor task; friendly ground units on the route; short weapon names; true courses; ETA kept;
  briefing images from `l10n/DEFAULT` only, no image inference. **Later, not now:** the pilot edits
  loadout and navigation plan and the edits come back as knowledge, so the page is built from data
  and nav numbers are computed.

  **DoD: PASSED** on tip `047089a1` (`plans/mi-brief-prose/dod-check.md`). Full
  `mission-interpreter`/`body-layer` suites, ruff format/check, `mypy --strict` all clean. Both
  stage reviews (0–3, 4–6) and both change-request re-reviews (comms-verbatim fix, performance fix)
  APPROVED; Security APPROVED (one non-blocking finding, [[MI-B6]]); Performance APPROVED after its
  one required mitigation landed and was re-reviewed. U1–U4 settled 2026-12-08 on the plan's own
  recommendations (user: *"go ahead and implement MI-8 unless there's something critical to ask"*)
  — U1 (MANPADS keyword), U2 (bubble-radius literal, pinned), U3 (800 m altitude ceiling) built as
  recommended; U4 (fixed-target naming gap) accepted as a named, documented limitation, not built.

  **Merge hash:** `e6a9ee2a` (2026-12-08).

  **Live acceptance: PENDING (live), carries `#needs-flight`.** Acceptance card:
  https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW (source `docs/acceptance/
  2026-12-08-mi8-brief-prose-card.md`/`.html`), naming `main` and
  `bash run-scripts/run-mission-interpreter.sh`. Not yet flown with a real mission and a live
  Ollama model — the page's own HTTP contract, filters, and geometry are test-proven; whether the
  condensed brief reads well to a pilot under real flight conditions, and whether the model's
  comms/NDB prose stays faithful once a real Ollama run is in the loop, cannot be proven by a
  fixture (see "Acceptance Boundary" in `dod-check.md`).

  **Inspect-and-adapt**: this milestone does not change what the next milestone should be or
  invalidate a downstream assumption. It is the first stage to read `friendly_flights`/`type_prior`
  for page-facing behaviour rather than storage only, which narrows (not widens) the future
  identification/territory-aware consumer's design space by giving it one worked example — a
  constraint for that future work to respect, not a reason to replan it now. No other MI milestone
  is open; mission-interpreter has no further planned stage beyond this one and MI-7's own
  `#needs-flight`.

  **Follow-up, 2026-12-08 — brief-page fixes from the first real flight test.** The user's `#needs-
  flight` flight above surfaced nine concrete issues, captured verbatim in
  `docs/acceptance/2026-12-08-brief-page-feedback.md` before any fix was attempted (capture-then-
  explore). Branch `feature/mi-brief-page-fixes`, **merged to main b581250c (2026-12-08)**, `plans/mi-brief-page-fixes/implementation.md`.
  Mission name from `.miz` `sortie` (never the storage hash); ATGM/rocket loadout totals corrected
  (pylon-pair halving for Shturm/Ataka, derived from the generated name's own `"- ATGM,"` marker,
  not a CLSID hand list); own-flight Follow/Escort fold built (does not fire on this mission's own
  `.miz` — no structural order exists; **user chose C**, leave to pilot editing, not a code fix);
  "Allied flights" renamed "Allied operations", text-named comms contacts matched into its table
  by callsign/type+count with their "what they do" role carried over (user amendment, same day);
  "Friendly ground" collapsed to one heading with sorted, ID-free lines; Comms and Navigation plan
  split into separate cards; "NDBs" renamed "Navaids"; radio presets reshaped into side-by-side
  R-863/R-828 channel/frequency tables. Follow-up commit (`37fc0956`) closed the Reviewer's three
  Optional Refinements plus a user-flagged duplicate (Skala line stating its radio/channel fact
  twice — stripped code-side, and the model's system prompt no longer writes it for fresh runs).

  Reviewer APPROVED twice (`review.md`, `re-review.md`), no required fixes either time. Security
  deep analysis APPROVED, no required fixes (every new string confirmed `textContent`-only, new
  regexes checked for ReDoS, `math.isfinite` guards confirmed present). Performance pass skipped
  (page-rendering only, no hot path). **DoD: PASSED** on tip `15a96d0e`
  (`plans/mi-brief-page-fixes/dod-check.md`) — full `mission-interpreter` suite (346 passed, 5
  skipped), ruff format/check, `mypy --strict` all clean.

  **Live acceptance: still PENDING (live), `#needs-flight` carries forward.** This pass could not
  re-fly the mission; it reproduced the real stored mission's page output directly against the
  current code (read-only replay of `understanding.json`) and confirmed it matches the
  implementation log's own figures exactly, but the condensed-layout readability, the prompt-tweak
  half of the Skala duplicate-fact fix (needs a fresh live-Ollama MI-4 run), and a fresh render
  with `mission_name` actually populated are all still unflown. Acceptance card updated in place:
  `docs/acceptance/2026-12-08-mi8-brief-prose-card.md`/`.html`, artifact
  https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW, naming `main`.

  **Merge hash:** filled in by the main loop at merge time — **hold requested by the user**: do
  not merge this DoD pass to `main` without the user's go-ahead (they are testing flight law in
  the root checkout).
