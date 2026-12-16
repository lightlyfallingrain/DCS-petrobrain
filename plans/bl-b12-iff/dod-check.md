# BL-B12 — Definition of Done (first batch: Stages 1, 2, 4, 5, 6)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Performed by the main loop under `/non-agentic-workflow` (self-check). Tested tree:
`68bf7361` + the launcher comment restore and docs/roadmap/notes in this commit (no code change
after the full runs other than one comment).

**Verdict: PASSED** — acceptance **PENDING (live)**.

### Acceptance boundary — what the fixtures cannot reach
- The brief page renders only in a browser: the card was desk-checked by the user once (title
  changed to "Questions for Player", "the form looks ok"); Send → Draw on map → chart viewer has
  not been exercised end to end against a live viewer.
- Whether the **friendly side** from WP0/WP1/landing is right on real missions, whether the
  **area word** feels redundant or missing in the cockpit, and whether a real group's heading is
  steady enough for the movement cue — only a sortie can say.
- Hot-start full MI run and "Briefing ready" on a hot start: tested in `test_briefing.py` only.

### Code Quality
- [x] Subprojects from the diff: `mission-interpreter`, `body-layer`, `launcher` (+ `run-scripts`,
  `plans`, `.claude`, `docs`, `notes`, roadmaps).
  - mission-interpreter: `fast-tests.sh --full` **591 passed, 5 skipped**; node `tests/js` 22
    passed; ruff/mypy pass.
  - body-layer: `fast-tests.sh --full` **4426 passed, 4 xfailed**; ruff/mypy pass;
    `defaults.toml` regenerated and read.
  - launcher: comment-only change; no venv exists for it in any checkout, so its suite could not
    run — `ruff check`/`format --check` on the file pass (body-layer's ruff).
- [x] No debug output added (two `print`s in `service/runs.py`/`__main__.py` are the service's
  existing console output); no TODOs.
- [x] No unhandled errors on data paths: every wire/HTTP input refused whole or per entry.

### Scope & Correctness
- [x] Matches the plan's first batch (U9); second batch named, not built.
- [x] No silent scope: hot-start full run is U12; console retirement is round 8.
- [x] Invariants: no DCS truth in IFF (grep), finite checks at every boundary, read-only `.miz`.
- [x] All files committed.

### Testing
- [x] Core logic covered (parser, geometry, evaluator, speech, scheduler update end to end, HTTP).
- [x] Rewritten tests were for behaviour the user retired (console, questions line, finish).
- [x] One pre-existing timing flake noted (`test_request_full_polls_until_done…`), passed in both
  full runs.

### Documentation
- [x] `review.md` rounds 1–5, all required fixes addressed; APPROVED.
- [x] Ledger: U1–U15 each built (place named in `implementation.md`) except **U7** (readback) —
  deferred to Stage 8, second batch, recorded on `[[BL-B12]]`; **U2** dropped Stage 4 by the
  user's answer (nothing to build).
- [x] `notes/`: `petrobrain-runtime-and-perception.md` (+2: border = side change; per-group cue
  computed per member), `mission-start-and-reset-patterns-bl-15.md` (+1: short grid references
  complete from WP0's zone/square).
- [x] Recurring-fix check: no prior memory matches this batch's required fixes (wording case/order).

### Security
- [x] `security-review.md` APPROVED (one low-risk finding fixed: `/airborne` set growth).

### Performance
- [x] `performance.md` APPROVED — MONITOR (≈42 ms/poll worst case at 150 contacts).

### Known deviation carried
- The plan's Co-moving row "no Update line for a change caused only by an areas re-send on the
  ground" is not built — rare (few reported contacts before lift-off); recorded on `[[BL-B12]]`.

### Acceptance
PENDING (live): card https://claude.ai/artifact/BPJVV4mGDNG4PRhjGYuHcL, source
`docs/acceptance/2026-12-16-bl-b12-iff-card.md`; `#needs-flight` on `[[BL-B12]]`; fly from `main`.

---

## DoD — second batch (Stages 3, 7, 8, 9, 10, 11, 12) — 2026-12-16

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.
Performed by the main loop (`/non-agentic-workflow`) — self-review. **Verdict scoped to tip
`7c043db9`** (code); the DoD commit adds only reports, notes, roadmap and card text.

### Code Quality
Subprojects from `git diff --name-only main..HEAD`: audio-adapter, body-layer, mission-interpreter.
- [x] Each: `ruff format --check`, `ruff check`, `mypy src` clean; full suite
  (`fast-tests.sh --full`) at `7c043db9`: audio-adapter **650 passed, 2 skipped**; body-layer
  **4467 passed, 4 xfailed**; mission-interpreter **602 passed, 5 skipped**.
- [x] No debug output or TODOs added (grep of added lines).
- [x] No unhandled errors on data paths: free-text model output refused per entry/box; model
  timeout reported as a reason, not raised; voice slot checked against three literals.

### Scope & Correctness
- [x] Matches plan Stages 3, 7, 8, 9 and Amendment 3 (10, 11, 12) plus plan-check fixes; the
  in-reach hostile cue removed as Amendment 3 says. One performance change (group verdict once per
  group) — user's choice B at the segment 3 boundary, behaviour unchanged (verdict counts identical).
- [x] Departure accepted at review: `Entry.iff` (the reserved field) instead of a new payload field.
- [x] Invariants: IFF reads belief and briefing only (no DCS coalition); hostile only from
  perceived firing; finite checks unchanged at every boundary.

### Testing
- [x] Core logic covered: judge-on-look/held, hostile sticks/silent, pilot side and contradiction,
  held merge, mission-memory hostile write, free-text reference check, timeout reason.
- [x] Every negative-space test has a recorded red run (`implementation.md`: 9 of 9 for Amendment
  3, 2 of 2 for round 9).
- [x] Removed tests are for behaviour the user retired (in-reach hostile).

### Documentation
- [x] `review.md` rounds 6–9, all required fixes addressed; APPROVED.
- [x] Ledger: U1–U15 as in the first batch's report; **U7** (readback) built in Stage 8
  (`render_iff_readback`, `test_readback_and_contradiction_wording`); **U16** (contradiction line on
  firing, kept) and **U17** (pilot wins, hostile underneath) built in Amendment 3
  (`_with_pilot`, `test_the_pilots_friendly_wins_over_hostile_and_is_contradicted`,
  `_iff_info` hostile-under-pilot test). Nothing deferred.
- [x] `notes/`: `petrobrain-runtime-and-perception.md` (+1 held-judgement bullet; the per-group
  bullet extended — it recurred in this feature), `mission-memory-bl-8.md` (+1: write-only, a
  loader must validate `Entry.iff`).
- [x] Recurring-fix check: round 9's wrong class name in a justification matches
  `dod/project_recurring_correct_conclusion_unearned_reason.md` (updated). Process signal: the
  per-group-property-per-member cost recurred inside one feature after being noted in `notes/`.

### Security / Performance
- [x] `security-review.md` APPROVED (Amendment 3 re-run: no findings; earlier low finding accepted).
- [x] `performance.md` APPROVED — MONITOR; straddle MONITOR closed by round 9.

### Acceptance boundary
Fixtures cannot reach: what the pilot *hears* in a live firing exchange (silence of "hostile" is
asserted on rendered text, not heard), whether the model reads real pilot sentences the way they
were meant, whisper's recognition of "set identification" in the cockpit, and whether "judged only
on a new look" feels right when units move unseen.

### Acceptance
PENDING (live): card https://claude.ai/artifact/BPJVV4mGDNG4PRhjGYuHcL republished to cover both
batches (source `docs/acceptance/2026-12-16-bl-b12-iff-card.md`); `#needs-flight` on `[[BL-B12]]`;
fly from `main`, ground start. Voice phrase executed through `match_transcript`: matches without
the wake word, goes to free speech with "Petrovich," — the card says so.

### Verdict
**PASSED** — merge via `/merge`; acceptance PENDING (live).
