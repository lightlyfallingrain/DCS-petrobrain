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

  **Follow-up, 2026-12-08→2026-12-09 — comms/route/loadout format, ten review rounds.** Two more
  real-flight feedback captures, before any fix (capture-then-explore):
  `docs/acceptance/2026-12-08-brief-comms-feedback.md` (whole-number frequencies, comms-line
  reformat into fields then a table, friendly-ground table, radio-channel double-tag, navaids
  misfiled under Allied operations, epistemic tag leaking into text, call-sign-as-name rule,
  template-placeholder brackets copied verbatim by the model) and
  `docs/acceptance/2026-12-08-brief-route-loadout-feedback.md` (route waypoint naming consistency,
  Mi-24-only ATGM/rocket pylon-pair halving, hardpoint-vs-pylon-vs-station wording). Branch
  `feature/mi-brief-comms-format` (based on `56e23d56`). `plans/mi-brief-comms-format/
  implementation.md` and `-route-loadout.md`.

  Also folded in, as explicit user decisions mid-branch rather than silent scope: **MI-B7**
  (`--no-questions` flag — the player questions have no consumer yet) and a per-run world-model
  position cache plus `--rebuild` (clears a mission's stored reading on its first `PUT` after
  service start, for re-testing a fix against a real mission without a stale cached reading).
  **MI-B8** filed 2026-12-09 (navaid MGRS column built, shows "—" until world-model gets a
  frequency-based beacon lookup).

  Ten review rounds, every required fix closed and reconfirmed by the next round (citation
  restored round 3; wingtip-suffix + sole-candidate purpose round 4's re-review; em-dash strip
  round 6; docstring regex-name citation round 7; console-brief tag leak round 8's re-review;
  stale docstring after call-sign restructure round 10). Rounds 7 and 10, and the separate
  route/loadout review, each report **no required fixes**. Security deep analysis **APPROVED**,
  no required fixes (`plans/mi-brief-comms-format/security-review.md`, batch `56e23d56..7cf57355`).
  Performance pass skipped — page rendering plus a bounded lookup cache, no hot path, same
  reasoning as MI-8's own prior precedent.

  **DoD: PASSED** on tip `a9e4a27e` (`plans/mi-brief-comms-format/dod-check.md`) — full
  `mission-interpreter` suite (396 passed, 5 skipped, real-mission fixtures gitignored out of this
  checkout), ruff format/check, `mypy --strict` all clean. No `plan.md`/`U<n>` ledger applies (an
  iterative flight-feedback cycle, not an Architect plan).

  **Process signal**: a stale-prose-docstring-in-a-restructured-function required fix recurred
  twice on this one branch (round 6: cited a regex name that no longer existed; round 9: described
  pre-restructure control flow) — both in the same function (`_split_comms_line`/
  `_comms_name_side`), both caught only by Reviewer, neither by mypy/ruff/tests (English prose, not
  code). Already captured as a reviewer pattern memory
  (`feedback_stale_docstring_in_same_function_restructured.md`, cross-linked to the round-6 memory)
  — noting here as the kind of repeat-in-branch signal this project treats as process debt rather
  than code debt.

  **Live acceptance: PENDING (live) for the round-10 placeholder fix's generalization to a second
  fresh mission; MI-B7/MI-B8 remain their own open backlog items with their own done-when
  criteria.** The branch's other fixes were each driven by and re-verified against a real flight
  already (acceptance docs above are the user's own verbatim words from those flights) — unusually
  far along for this gate. Batches with MI-8's own still-open `#needs-flight` items; one sortie on
  `main` can clear several at once. See "Acceptance Boundary" in `dod-check.md`.

  **Merge hash:** filled in by the main loop at merge time.
