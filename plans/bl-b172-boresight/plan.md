# BL-B172 — "Scan / target / engage boresight" — plan

Status: APPROVED by user 2026-12-18 (F1, F2 below confirmed ok).
Written in Plan mode to this file only; copying into the repo
(`plans/bl-b172-boresight/plan.md` on the feature worktree) is an
implementer-stage action, not done here. Source spec:
`body-layer/ROADMAP/BL-B172.md` (user's words) + the five decisions settled
with the user on 2026-12-18 (below). Nothing in the repo changes until an
implementer agent is given a stage.

## Goal (user's words are the spec)

Three short commands that direct Petrovich at what the pilot already has in
front of him — *"scan boresight"*, *"target boresight"*, *"engage
boresight"* — because pointing the nose is something the pilot is already
doing on an attack run (root `CLAUDE.md`, "Whose job is whose"). No
bearings, no clock codes.

## Decisions settled with the user (2026-12-18)

- **D1 — Boresight area = the measured ASP-17 field.**
  Azimuth ±4.3°, elevation +4.6° / −14.9° about the nose (aircraft-layer
  `sight.lua`: `ASP17_FIELD_AZ_HALF_DEG = 4.3`, elevation bounds derived
  from the measured mark calibration, shipped field ≈ +4.6°/−14.9°).
  Outside that box does not count as boresight at all. The ASP-17V is the
  pilot's sight (`project_asp17v_not_petrovichs`); only its *field* is
  borrowed as an area — Petrovich never writes to the sight through this.
- **D2 — "Scan boresight" drives all three optics, sight only if ready.**
  Same posture as the existing `point.scan` rule action
  (`CrewConsole.scan_point`, `config/rules/README.md`): naked eye +
  binoculars always; the 9K113 sweeps the same area too, but only where
  OBSERV is already on / gyros aligned and its gimbal reaches — it never
  turns OBSERV on for this command.
- **D3 — "Target boresight" scans first when nothing is known there.**
  If a known contact is already in the box, target it at once. If not,
  start the D2 boresight scan and hold a pending "target boresight"
  intent: the first poll where a contact is known inside the box,
  target it (BL-B168 ranking, D5) and speak the normal target readback.
  If the scan window expires with nothing found, speak
  *"Unable, nothing on the nose."* once and drop the intent. The box is
  body-relative and re-evaluated every poll, so the pilot steering the
  nose onto the target is exactly how the pending intent succeeds.
- **D4 — "Engage boresight": exact "engage", and NO scan-first.**
  The word *engage* itself must be heard exactly — no fuzzy verb match,
  no BL-B166 held-repair fill, no brain template pick
  (`brain-layer`/`template_pick.py` must never offer it;
  `belief.voice_repair.NEVER_GUESS_TOKENS` already contains `"engage"`
  and `"select_target"`, which the repair layer honours — the plan adds
  the matcher-side exactness, Stage 1). Engage resolves only among
  *already-known* contacts in the box; nothing known there =
  *"Unable, nothing on the nose."* immediately. (Deliberate asymmetry
  with D3: target looks, engage acts only on what is known.)
- **D5 — BL-B168 ranking unchanged inside the box.**
  The HUD box is a filter, not a ranking. Inside it, `belief.target_choice`
  ranks exactly as BL-B168 shipped: IFF (hostile > enemy > no verdict >
  neutral > friendly) → believed danger (widest believed engagement
  envelope) → nearness to ownship; group first, most dangerous unit in
  the group. Consequences kept from BL-B168:
  - *target boresight* may open the "Which one? Group 1 … Group 2 …"
    question (`Choice` → `PendingTargetChoice`) when the most dangerous
    group is not the nearest in its IFF tier;
  - *engage boresight* never asks — it takes the top unit outright
    (`_resolve_attack_target`'s existing posture).
  This supersedes the roadmap's original *"nearest the boresight line
  wins first"* phrasing, per the user's Q5 answer.

### Also settled with the user (2026-12-18, "F1 - ok / F2 - ok")

- **F1 — "boresight" the word: exact too.**
  The chosen Q4 option wording allowed "boresight" to fuzz; every
  existing slot parser in `audio-adapter/command_matcher.py` matches
  slot words exactly against the normalised transcript, and a fuzzy
  "bore-sight"/"boresite" that still engaged would weaken D4's point.
  Decided: the boresight slot is recognised only on the exact
  normalised word `boresight`; a mis-hearing falls through to the
  ordinary pipeline and, for engage, to "say again" — never a guess.
  (Existing fuzzy *verb* matching for ordinary `engage <what> <where>`
  is grandfathered and unchanged; exactness is scoped to the new
  boresight branch only.)
- **F2 — Scan-first window for target boresight: 15 s (tunable).**
  Long enough for one full binocular/sight sweep of the box while the
  pilot holds the nose on, short enough not to hang. Implemented as a
  body-layer tuning constant (see Stage 2), default 15 s, status
  `agreed-guess`, for the user to adjust after flight trial.

## Design overview

```
 pilot says ─► audio-adapter (matcher) ─► token+slots ─► body-layer CrewConsole
                                                                │
 "scan boresight" ──► new token scan_boresight ────────────────┤ standing boresight scan (D2)
 "target boresight" ► select_target + {boresight: True} ───────┤ known-in-box? ─yes► _select_contact
                                                                │        no► start scan + pending intent (D3)
 "engage boresight" ► engage + {boresight: True,              │
                       exact verb only} ──────────────────────┤ known-in-box? ─yes► BL-B168 top ─► engage flow
                                                                │        no► "Unable, nothing on the nose."
 per poll (body.py): drain_boresight_target() ── pending intent sees a contact in the
   box ─► _select_contact (target) / expiry ─► "Unable, nothing on the nose."

 box test (pure, body-layer): within_boresight(azimuth_deg, elevation_deg)
   = |az| <= 4.3 and -14.9 <= el <= +4.6        (tuning constants, Stage 2)
   candidates: known contacts from _report_scope-style facts, azimuth+elevation
   in the body (nose) frame — the same frame attack_run already converts to.
```

Placement decisions (rationale, not code):

- **Matcher lives in audio-adapter** (`command_matcher.py` +
  `vocabulary.py`), because that is where every other slotted command's
  verb/slot parsing lives and where the whisper prompt is biased from
  (`PHRASES` → `recognised_words()` → `to_prompt()`; adding the phrases
  there is what makes whisper hear "boresight" at all — BL-B130's
  `fit_prompt` budget is ample for one word). Body-layer never imports
  audio-adapter (module independence); it receives token + slots only.
- **No new token for target/engage**: reuse `select_target`/`engage`
  with a `boresight` slot, exactly as `referent` was added for BL-B102
  ("target that"). One handler path, BL-B168 ranking shared, weapon
  slot (`engage boresight missiles`) keeps working with zero new grammar.
  "Scan boresight" gets its own token `scan_boresight` (like
  `scan_ahead`/`scan_left` — a distinct standing-scan behaviour, not a
  slot on `report`).
- **Body-layer owns the box, the pending intent, and all speech.**
  Geometry constants are behaviour-affecting, so per the project
  invariant they go through `body-layer/src/tuning.py`
  (`tuning.real(...)` with `lo`/`hi` + `#:` comment) and
  `config/defaults.toml` is regenerated and verified
  (`tools/generate_defaults.py --write`, `test_tuning_defaults_toml.py`).
  No raw literals scattered in handlers.

## Stages

### Stage 1 — audio-adapter: matching (no behaviour change in body-layer)

Files: `audio-adapter/src/vocabulary.py`, `audio-adapter/src/command_matcher.py`,
`audio-adapter/tests/test_command_matcher.py`, `audio-adapter/tests/test_vocabulary.py`.

1. `PHRASES`: add `"scan_boresight": ("scan boresight",)`,
   `"select_target"` gains bias phrasing `"target boresight"` /
   `"set target boresight"`, `"engage"` gains `"engage boresight"`.
   (`boresight` enters `recognised_words()`/the whisper prompt by
   construction; `test_vocabulary.py` prompt-budget test must stay green.)
2. `TOKENS`: add `scan_boresight` (voice-only posture like the other
   scan tokens; hand-sync note in `vocabulary.py`'s docstring updated).
3. Matcher branches, ordered with the existing slotted branches:
   - *scan*: verb fuzzy-matched like other scan verbs (`VERB_FLOOR`),
     slot `boresight` recognised on the exact normalised word
     `boresight` (F1) → `token="scan_boresight"`, `slots={"boresight": True}`.
   - *target*: inside the existing select-target branch,
     `_parse_select_slots` gains a `boresight` slot on the exact word;
     boresight counts as a `where` for the `_where_slot_count` guard
     (so "target boresight two o'clock" is ambiguous→`None`, same as two
     `where`s today).
   - *engage*: **a dedicated branch ahead of the generic engage
     branch** requiring the normalised first content word to be exactly
     `engage` (string equality, not `VERB_FLOOR`) *and* the exact word
     `boresight` present; slots = `{boresight: True}` plus `weapon` if
     spoken. A fuzzy verb ("engaje boresight") must **not** enter this
     branch and must not resolve to boresight-engage by any later path
     (phrase-table sound match included — pinned by test). Generic
     fuzzy `engage <what> <where>` is untouched.
4. Free-speech guard: ordinary sentences containing "boresight"
   ("check your boresight", "bore sight") resolve to no token
   (`test_free_speech_guard_sentences_never_resolve_to_a_command` stays
   green; add the new near-misses explicitly).

Tests (audio-adapter): exact forms for all three commands; weapon slot
on engage boresight; mis-heard engage verb → no engage token;
mis-heard/garbled boresight → no boresight slot; target+clock
ambiguity; branch-order pin with neighbours (select/engage/step).

### Stage 2 — body-layer pure geometry + tuning (no wiring yet)

Files: new `body-layer/src/belief/boresight.py` (or a section of
`perception/gaze.py` — implementer picks existing-home precedent at
build time; belief-side is preferred since the box filters *believed*
contacts, and `perception` must not import `belief`),
`body-layer/src/tuning.py` declarations, regenerated
`body-layer/config/defaults.toml`, `body-layer/tests/test_boresight.py`.

- Constants (tuning, `agreed-guess`, measured-provenance comment):
  `BORESIGHT_AZ_HALF_DEG = 4.3`, `BORESIGHT_EL_UP_DEG = 4.6`,
  `BORESIGHT_EL_DOWN_DEG = -14.9`, `BORESIGHT_TARGET_SCAN_TIMEOUT_S = 15.0` (F2).
- Pure predicate `within_boresight_box(azimuth_deg, elevation_deg)` —
  finite-checked (`math.isfinite`, sane-values invariant: non-finite →
  outside), boundaries inclusive.
- A fact→(az, el) helper reusing the existing body-relative conversion
  (`belief.attack_run`'s heading-relative→body-relative machinery and
  the `_fact_*` accessors `_choose_attack_target` already uses):
  azimuth first, elevation **relative to the nose line including
  aircraft pitch** (the ASP-17 field is body-fixed, not horizon-fixed).
  Stage task: verify the frame with a pitched-airframe unit test
  (contact dead ahead on the ground while pitched −8° must compute
  elevation ≈ −8°-ish inside the box, not 0°) before any handler uses it.
- Unit tests: each boundary ±epsilon on all three sides; non-finite
  inputs; pitched-frame case; `defaults.toml` regenerated and matching
  `--print-tuning`.

### Stage 3 — body-layer: "scan boresight" standing scan (D2)

Files: `body-layer/src/belief/crew_console.py`,
`body-layer/src/body.py` (gaze/sight resolution), tests.

Handler (new token `scan_boresight`, dispatch beside the existing scan
tokens): register a standing scan via the existing scan-task machinery
(`_handle_scan`'s `scan_area`/`tools.scan_area` path — the implementer
confirms at build time whether a `RelativeSector`-style area or
`commanded_legs=(12,)` on `ScanPlan` is the cheaper honest reuse; the
*observable* contract is fixed either way):

- naked eye: gaze held in the boresight box (12 o'clock leg, azimuth 0);
- binoculars: `SearchBox(center_azimuth_deg=0, half_width_deg=4.3, …)`
  swept by the existing `_search_sweep` machinery (the `scan_point_box`
  shape, rebuilt per poll; `near_m`/`far_m` from the player-bubble/range
  caps, `height_m` from ownship AGL — implementer pins the exact
  construction so the sweep's depression bands cover +4.6°…−14.9° at
  battle ranges, with a test);
- 9K113: joins only if already sighting (`sight_phase_is_sighting`) —
  the bounded-look sweep over the same box (`_sight_in_regard_sweep`,
  already gimbal-filtered ±60°/+20/−15°, box is well inside), never
  turns OBSERV on, stands down silently when the sight is busy/off or
  an attack run owns it (same posture as `point.scan`'s sight half);
- standing until "cancel scan"/a newer scan command (existing
  superseding-token sets gain `scan_boresight`); `ON_GROUND` refusal
  like every scan command; readback reuses `render_scan_readback`
  wording shape → *"Scanning boresight."*

Also: `scan_boresight` added to every token set that enumerates scan
tokens today (`_LOOK_COMMAND_TOKENS` gate, reply-deferral lists,
`voice_commands` typed-console surface) — grep-enumerate, don't guess.

Tests: task registration + standing-until-cancel; on-ground refusal;
sight joins only when sighting (and its absence changes nothing else);
superseded by a newer scan; box construction covers the elevation band
at 1 km / 3 km / 6 km test geometries.

### Stage 4 — body-layer: "target boresight" (D3 + D5)

Files: `crew_console.py`, `body.py` (per-poll drain), `speech.py`
(unable template), tests.

1. `_handle_select_target` gains the `boresight` slot branch
   (validated like `referent`): candidates = known contacts whose
   body-relative (az, el) pass `within_boresight_box` (Stage 2 helper,
   facts via the same enrichment/`describe_contact` facts
   `_choose_attack_target` consumes). Rank with the existing
   `target_choice.choose(candidates_from(...))` — **no new ranking**.
2. Known-in-box → existing `_select_contact` (deferred readback,
   group-mates watched, `Choice` → `_ask_target_choice` question) —
   unchanged code paths.
3. Nothing known → start the Stage 3 scan (same helper the scan token
   calls) **and** arm `PendingBoresightTarget` on the console
   (slot-shaped like `PendingRepair`/`PendingTargetChoice`:
   `asked_sim`, `expires_sim = now + BORESIGHT_TARGET_SCAN_TIMEOUT_S`).
   Immediate speech: none beyond starting the scan — the terminal
   line comes when the intent resolves (keeps the one-command feel of D3).
4. `body.py` calls `CrewConsole.drain_boresight_target(now_sim)` once
   per poll beside `drain_pending_point_request`/`drain_events`:
   each poll, re-run the known-in-box choice; first hit →
   `_select_contact` (or the BL-B168 question); expiry with no hit →
   speak *"Unable, nothing on the nose."* once, clear intent.
   Lifecycle rules (pin by test): cancelled by "cancel scan"/"cancel
   task", by any newer scan/target/engage command, on mission restart,
   and silently if an attack run engages meanwhile.
5. Speech: add unable reason template (e.g. key `"BORESIGHT_CLEAR"`
   → *"Unable, nothing on the nose."*) in `speech.py`'s
   `_UNABLE_TEMPLATES`; reuse `render_target_readback` /
   `render_target_choice` verbatim for the success paths.

Tests: known-in-box targets immediately (no scan started); blank box →
scan started + intent armed, contact appearing on a later poll →
selected with correct BL-B168 winner (dangerous-over-near case pinned);
expiry → unable line once; cancel/newer-command supersession; attack
run engages → intent dropped silently; on-ground refusal matches scan.

### Stage 5 — body-layer: "engage boresight" (D4 + D5)

Files: `crew_console.py` (`_handle_engage`), tests.

1. `boresight` slot branch in `_handle_engage`, ahead of the
   what/where branch: candidates = known-in-box (Stage 2), ranked by
   the existing `_resolve_attack_target` path (top unit outright,
   never asks — D5). No scan is started, no intent armed, ever.
2. Nothing known in box → `render_unable("BORESIGHT_CLEAR")`
   (*"Unable, nothing on the nose."*), no attack-run transition, no
   `attack_run_weapon` set.
3. Hit → fall into the existing engage tail unchanged (task
   registration, group-mates watched, `attack_run_transition =
   "engage"`, weapon slot incl. the `"missiles"` seat/readiness gates
   ahead of everything, `render_engage_readback`). Reuse, don't fork:
   the branch's only job is producing the same `contact_id` the
   what/where branch produces today.
4. Guard (pinned by test): a `boresight` slot can only arrive via
   Stage 1's exact-verb branch; a hand-typed `!voice engage boresight`
   console line goes through the same matcher, so the typed surface
   obeys the same exactness.

Tests: engages top-ranked known contact in box (dangerous-over-near
pinned); blank box → unable, no transition, no scan task registered;
outside-box-only contacts → unable; `"engage boresight missiles"`
keeps seat/readiness gates; already-engaged/armed postures unchanged.

### Stage 6 — docs, roadmap, checks, flight card

- `body-layer/ROADMAP/BL-B172.md`: decisions D1–D5 + F1/F2 recorded,
  status flipped on merge; `body-layer-backlog.md` index line updated.
- `docs/acceptance/` flight card (`#needs-flight`): on `main`, the
  three commands, expected behaviours per D1–D5 incl. the two
  asymmetry checks (target scans first / engage does not), exact-engage
  check (mumble the verb → say again), and the pitched-nose elevation
  check (target low ahead while nose-down).
- Checks, run per subproject touched (audio-adapter **and** body-layer):
  `ruff format`, `ruff check`, `mypy src` **from inside each subproject**,
  `pytest -q`. Mechanism and calibration separate commits (constants in
  Stage 2 land apart from Stage 3–5 wiring if split across commits).
- Performance note (one line in the stage report): matcher cost of the
  new branches is three normalised-word comparisons on a path already
  doing the same for every slotted branch; re-measure only if the bench
  shows it. No security-deep-dive trigger expected (no new input
  surface, no network change; slots are the existing typed shapes).

## Out of scope

- Fuzzy "boresight" recognition beyond the exact word (F1); brain-layer
  template pick for these commands (BL-B174 machinery explicitly must
  not offer engage-boresight; adding it to any always-exclude list it
  keeps is a Stage 1 checklist item if such a list exists).
- "Engage boresight" with a spoken range/class qualifier
  ("engage boresight missiles" only via the existing weapon slot).
- Any change to ordinary `engage <what> <where>` verb fuzziness.
- ASP-17 read/write changes in aircraft-layer (field constants are
  copied as numbers into body-layer tuning, with provenance comments —
  the values are already measured and shipped there).

## Risks / open items for the implementer to close at build time

1. **Elevation frame** (Stage 2 gate): if no existing helper yields
   nose-relative elevation with pitch removed, that conversion is new
   geometry and wants its own focused tests (attack_run §17 boresight
   decomposition is the precedent).
2. **Binocular sweep bands** for a direction-box with no fixed ground
   point (Stage 3): `SearchBox` was built for `scan_point`; confirm
   near/far/height construction covers the full +4.6°/−14.9° band at
   1–6 km without sweeping empty sky bands uselessly.
3. **Sight half when OBSERV on but mid-phase-change**: reuse
   `point.scan`'s exact join condition rather than inventing one.
4. **Prompt budget** (BL-B130): if `fit_prompt` ever truncates, the
   IRSA-first drop order must not be silently relied on for
   "boresight" — the Stage 1 vocabulary test is the guard.

## Acceptance (what "done" looks like in flight)

Pilot points the nose at a group, says *"target boresight"* → Petrovich
targets that group's most dangerous unit (or asks BL-B168's question).
Nothing there yet → he scans the nose box and targets what he finds,
or says *"Unable, nothing on the nose."* *"Engage boresight"* engages
only a known contact in the box and must be heard exactly; mumbled, it
gets "say again", never a guess.
