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

  **Merge hash:** _filled in by the main loop at merge._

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
