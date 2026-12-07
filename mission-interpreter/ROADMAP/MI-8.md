# MI-8 — The pilot's brief as a LAN page

- [~] **MI-8 — The pilot's brief as a LAN page: a condensed, relevance-filtered brief beside the
  mission's own briefing images, served by the MI service the way the chart viewer serves its
  charts.** #status/in-progress Opened 2026-12-08 from `/explore the prose section and what is
  relevant in briefing`, after a story-heavy CSAR mission's MI-7 brief came out padded with world
  news and missing the actual task. Branch `feature/mi-brief-prose` (based on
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
