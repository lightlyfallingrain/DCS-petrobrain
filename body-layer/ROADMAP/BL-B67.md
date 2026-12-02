# BL-B67 — The 9K113 sight, entry 3 of 3: the ATGM attack run

- [~] **BL-B67 — The ATGM attack run on the 9K113: azimuth-only guidance, in-range/out-of-range,
  the launch callout, impact, and resetting the guidance transmitter.** #status/in-progress
  #needs-flight

  ## 2026-11-27 (later) — batch B parked by the user, draft committed

  **Waiting, by the user's direction** (*"Leave BL-B67 as is. Commit anything not committed on the
  branch and leave it waiting."*). Every attempt to build or review batch B was stopped by
  Anthropic's safety checks (`general_harms`), four times across two sessions; request IDs in
  `todo/todo/X-T31.md`. The draft Stages 5–7 is committed as WIP `b469e99a` on
  `feature/bl-b67-batch-b` (pushed; worktree `../DCS-petrobrain-b67b`).

  State of the draft, checked 2026-11-27: aircraft-layer 1090 tests pass, body-layer 3834 pass
  (4 xfail), mypy clean both; lint/format findings are only in old `research/` files and match
  `main`. Stage 5 written with unit tests, incl. the Security carry-forward bound
  (`MAX_OWN_WEAPON_TYPE_NAME_LEN` = 48). Stage 6 written (sequences, step→station map,
  effectors) — **no tests of its own**. Stage 7 wired (`decide_atgm_run` now called per poll in
  `body.py`) — **no integration tests**. Not checked against the plan, not reviewed.

  **User's plan for resuming, in a new session:** Stage 6 unit tests if they get through; Stage 7
  unit tests only, **no end-to-end test**; anything stopped is marked untested and left.

  ## 2026-11-27 — Stage 0 sortie flown; knob re-probe owed

  Answers in `docs/acceptance/2026-11-27-bl-b67-stage0-probe-feedback.md`. **Q1** payload feed works
  (8 stations, counts, no names; count drops on the shot's own poll; `CurrentStation` did not follow
  the hand-turned knob). **Q2** names `Ataka_9M120`, `AT_6`, `C_8CM`, `C_8`. **Q5** Radiation Reset
  (3029, device 7) works. **Q6** `S_EVENT_SHOT` arrives for every own shot with `event.weapon`;
  guided filter `category == 1 and guidance == 8`; `isExist()` false within ~0.2 s of the first
  `S_EVENT_HIT`; HIT fires on every unit in the blast, so it does not name the aimed unit. **Q3**
  unanswered: the probe wrote the knob to device 7 (I9K113) instead of 6 (WEAP_SYS) —
  `aircraft-layer/research/2026-11-27-bl-b67-shscho-knob-command.md`; fixed, re-probe card section
  added. **Re-probe flown same day: Q3 answered** — `GetDevice(6):performClickableAction(3038,
  n*0.1)` sets arg 963 absolutely to n × 0.1; step n = `Stations[n]` (one shot, step 1 → station 1;
  user confirmed: *"this is true"*); `CurrentStation` never follows the knob, so the selected station is read from arg 963.
  Batch B Stage 6 (effectors) is unblocked on Q3.

  ## 2026-10-29 — DoD: batch A merged, batch B waiting on the Stage 0 sortie

  **Batch A (Stages 1-4, plus the Stage 0 probe files) passed DoD and merged to `main`
  (`7e9266ea`).** This is **not** the milestone done. `atgm_run.decide` (Stage 3) and the payload
  feed (Stage 4) are not wired into `body.py`'s poll loop yet. **Stage 1/2 are live, though** —
  corrected at merge time from the DoD's "nothing changes" wording, checked against `body.py`:
  `engage … missiles` starts an ATGM run (`drain_atgm_engage`), which says "Observ on, wait." or
  the guidance-unit refusal, pins the sight on the target (`sight_lock_contact_id`), drops
  guidance to azimuth-only (`vertical=False`) and aims at one unit (`single_unit`). No launch,
  impact or knob action happens yet.

  **What landed** (`plans/bl-b67-atgm-run/plan.md`, `implementation.md`, `review.md`,
  `performance-review.md`, `security-plan-review.md`, `security-review.md` — all in
  `plans/bl-b67-atgm-run/`):
  - Stage 1: the `AtgmRunState` lifecycle skeleton in `body.py`, `attack_run_weapon` on
    `CrewConsole`, the azimuth-only `vertical=False` departure from `BL-14`, the sight lock
    (`sight_lock_contact_id`) that pins the look and suppresses the dwell break during a run.
  - Stage 2: `Percept.aim_unit_direction` — single-unit aim (nearest cluster member to the gaze
    centre) replacing the cluster centroid on the sight-goal path, under the same no-omniscience
    fence as `relative_direction`.
  - Stage 3: `belief/atgm_run.py::decide` — the full state machine (Preparing → Tracking →
    InFlight → Resetting → Selecting), the range-call latches, the in-flight speech hold and its
    pass-through set, the guidance-ladder floor settle, all seven tunables in `tuning.py`/
    `defaults.toml`.
  - Stage 4: the aircraft-layer payload feed end to end (`Export.lua`'s `push_payload_state`,
    `schema/payload.py`, `PayloadCache`, `GET /payload/latest`, `aircraft_client.
    get_payload_latest`).
  - Stage 0: the probe sortie's own disposable Lua (`Export.probe-weapons.lua`,
    `petrobrain-damage-events-probe-hook.lua`) — reviewed, fixed (see below), not yet flown.
  - All required Reviewer fixes landed and were verified directly (grepped/read, not taken on
    report): `CLAUDE.md`/`STRUCTURE.md`'s `aim_unit_direction` sibling-field text (Stages 1-2);
    `ATGM_MIN_RANGE_M` wired into `_maybe_range_call` and the N2
    (`CONTACT_ENGAGEMENT_CHANGED`-held-in-flight) test added (Stage 3); the Stage 0 probe's
    knob-auto-advance delayed `ADVANCE_DELAY_S` past the count-drop rather than switching on the
    same poll as a launch.
  - Reviewer/Performance/Security (plan review + batch-A deep analysis) all **APPROVED**, the
    latter two with no required fixes; Security's one carried-forward item (an independent
    parser-side length/charset bound on the own-weapon `<type>` field in `schema/firing.py`) is
    Stage 5's, tracked in `security-plan-review.md`'s re-review ("Required Plan Changes" item 1)
    and **must land in the same commit as Stage 5**, not after.
  - **Amended at merge**: `plans/attack-run/plan.md` Decision 15 marked `REVISED` (Stage 1 now
    reads `attack_run_weapon`/`"missiles"` and gates the ATGM run on it — the decision's "nothing
    reads it yet" premise no longer holds).

  **The Stage 0 probe sortie is published and ready to fly, not yet flown**:
  [test card](https://claude.ai/artifact/QyBjsW7tpswWzD63Zigbd5),
  `docs/acceptance/2026-10-29-bl-b67-stage0-probe.md` — both now name branch `main`. (Both
  originally named `feature/bl-b67-atgm-run`, correct when published before this merge; DoD
  caught the staleness by actually reading the live card rather than trusting the plan's own
  input list, and corrected both — the probe `.lua` files are part of batch A's diff and are on
  `main` as of this merge.) It answers Q1 (payload shape/timing), Q2 (ATGM object names, for exclusion),
  Q3 (knob-step↔station mapping), Q5 (Radiation Reset), and the load-bearing Q6
  (`S_EVENT_SHOT`/`event.weapon` reliability for the 9M114/9M120). `#needs-flight` on this entry
  covers exactly this sortie.

  **What batch B (Stages 5-7) waits on**: the Stage 0 sortie's answers. If Q6 fails (no
  `event.weapon`, or `isExist()` doesn't flip as expected), Stage 5 is replaced by the
  world-object-diff fallback the plan already names as an escalation, not a silent swap. Stage 8
  (live acceptance of the whole run) additionally waits on `[[BL-B80]]` Flight A (sight-pointing
  accuracy), per this plan's own stated premise.

  **Milestone-completion question, answered**: this batch does not change what the next milestone
  should be or invalidate a downstream assumption — batch B was already planned as the next step
  before this merge, and nothing discovered in Stages 1-4 (the re-point gap, the `ATGM_MIN_RANGE_M`
  gap, the knob-during-flight risk) changes the plan's own Stage 5-7 design, only adds a named
  precondition on Stage 7's dispatch (see below) and a card caveat on Stage 0's own flight.

  **Carried forward as a hard precondition on Stage 7's dispatch** (not optional to drop): `body.py`'s
  engage-apply block must stop building a fresh `AtgmRunState` on every re-point and instead
  `replace()` the standing one when a run is already active, keeping `phase`/in-flight/
  `selected_step` per the plan's own Co-moving Fields table — verified inert today only because
  `atgm_run.decide` is called from nowhere in production code yet (confirmed by grep against the
  whole tree: the only reference is the dataclass import). The moment Stage 7 wires `decide` in
  without this fix, a re-point mid-flight silently forgets the missile is in flight. This is the
  tenth recorded instance of this project's recurring stale-state-on-transition defect shape
  (`.claude/agent-memory/dod/project_recurring_stale_state_on_transition.md`) — the first where the
  plan's own table was already correct and only the construction site drifted from it.

  **Carried forward as a flagged risk on the Stage 0 flight itself** (now documented in the test
  card, Reviewer's required fix for that stage): the probe's auto-advance switches the ATGM
  selector knob on the same poll the payload count drops, which may be while the first missile is
  still in flight — unknown whether that disturbs guidance in DCS. Delayed `ADVANCE_DELAY_S` past
  the drop in the fix that landed, closing the gap the Stage 0 review raised before the sortie was
  flown, not after.

- [ ] Earlier scope, superseded by `plans/bl-b67-atgm-run/plan.md`:
  **Specification: `docs/concept/9K113.md`** plus
  `docs/acceptance/2026-10-15-9k113-sight-direction.md` §5.
  **Missile data: `body-layer/research/2026-10-14-9k113-warmup-atgm-procedure.md`, "Addendum,
  2026-10-15"** — the user supplied the sources himself and the speed/range gap is closed.

  Minted 2026-10-15 from the `[[BL-B64]]` split (user direction §5: *"Only then can we add the ATGM
  attack run"*). **Entry 3 of 3, and deliberately last.** Kept thin on purpose — this is not
  designed yet, and should not be until entries 1 and 2 have landed.

  ## Hard preconditions, all of them outside this entry

  - **`[[BL-B64]]`** — there is no 9K113 optic without it. From the `BL-14` explore: *"ATGM guidance
    is with 9K113 only, there is no naked eye channel for ATGM guidance."*
  - **`[[BL-B66]]`** — the whole of the effector axis. The run arms a circuit, selects a pylon and
    slews a real sight.
  - **`[[BL-B65]]`** — the weapons safety circuit switch (arg 673), which the specification requires
    be its own item before the run.
  - **`[[BL-B63]]`** — *"this is where the selective fast lane stops being optional."* The run slews
    the **sight** to track a moving unit, a second inspect-and-adapt loop against a 1.0 s poll, and
    the user named 9K113 missile guidance as that fast lane's second consumer explicitly.
    (`AC-B3` is not a prerequisite — the dependency runs the other way; see its own entry.)

  ## What reuses `[[BL-14]]`, and what differs

  **Most of it reuses `BL-14`** — the register rules from
  `docs/acceptance/2026-10-14-attack-run-guidance-direction.md`: o'clock outside the ±15° sector,
  qualitative *"come left"* / *"a bit right"* inside it, one *"lined up"* then silence, the
  `", obstructed"` qualifier composing onto any tier-1 utterance, change-driven cadence, one voice
  with the inter-utterance gap, and **one contact is the target** (mechanically forced here too —
  one crosshair cannot point at two units).

  Where it differs:

  - **Azimuth only**, which removes `BL-14`'s vertical half entirely, so its aligned conjunction
    becomes a single gate. A real departure from what shipped; flag it rather than inheriting it
    silently.
  - **The target is tracked, not held.** `BL-14` guides the *aircraft*; this also slews the *sight*.
  - **New utterances with no `BL-14` analogue**: *"in range"* / *"out of range"* (once each), the
    launch callout, *"impact"* (with hit/miss if detectable), and the transmitter reset 1 s later
    (arg 882, `LAlt+R`).
  - **A 400 m minimum range** that both missile families share and that `BL-14` has no concept of.

  ## Target selection is now harder than the first plan assumed

  **User direction §2 establishes there is no elevation readout on the sight at all** — only an
  azimuth arc. `BL-14` uses the vertical axis as a *discrimination* aid for picking the right unit;
  the 9K113 crewman cannot read one. So **ATGM target selection cannot discriminate vertically the
  way `BL-14` does, and selection has to come from somewhere else.** That has to be solved in this
  entry rather than assumed away, and it is the main reason this entry is not thin by accident.

  Note also that `[[BL-B62]]`'s relative-direction channel names **this** entry as its candidate
  consumer — *"a tracking task, not a describing one"* — and should be built on from the start rather
  than retrofitted. That needs a non-zero `RELATIVE_DIRECTION_SIGMA_DEG` (`BL-14` ships it at `0.0`,
  defensible for a commanded bounded manoeuvre and not for routine output) and replaces `BL-14`'s
  two-file grep fence with a considered rule rather than deleting a test.

  ## The missile data gap is closed; two open decisions remain the user's

  From the 2026-10-15 addendum: **Shturm 345 m/s, 400–5,000 m; Ataka 400 m/s average (550 peak),
  400–6,000 m**, so flight time is computable (~14.5 s to 5 km, ~15 s to 6 km). The earlier interim
  — speak the missile word, suppress the time and the range callouts — **loses its premise** and was
  correct only while the numbers were unknown.

  - **The missile word is a loadout read, not a constant.** *"Hind can carry **either** 9K114 Shturm
    **or** 9M120 Ataka."* "Shturm" is right *today* only because DCS has not shipped the Ataka
    family; derive from the loaded store and fall back to generic `"missile"`.
  - **Speed and max range belong in `X-T26`'s configurable set as two per-family profiles**, not as
    inline numbers — the ~40% speed difference is large enough to be audible in a spoken flight time.
  - **One caution that keeps the original reasoning alive:** these are Wikipedia figures, not DCS's
    own weapons tables. An unverified community number must not be encoded as fact, so **DCS's
    shipped `db_weapons*.lua` remains the authoritative read** — a file read, not a flight — before
    any of these numbers reaches a callout the pilot trusts.
  - Two decisions carried from `plans/9k113-sight/plan.md` (its Decisions 4 and 5) are this entry's
    to settle, not `BL-B64`'s: **which missile word to speak**, and **the flight-time callout's
    interim**.

  **Readback note (`[[BL-B90]]` Stage 4, 2026-10-24):** arg 962 (launch permission lamp) and arg 673
  (the weapons safety bar) are no longer read continuously by anything after Stage 4 —
  `push_cockpit_switch_state` is gone, and `GuidanceUnitState.launch_perm_observed`/
  `weapon_safety_observed` currently have no reader. This entry chooses, for each, whether it goes
  into `body-layer/config/sequences/mi-24p/polled.toml` (continuous, if the run needs to react to a
  state change on its own) or is read at need via a trigger's own one-shot read (if it is only ever
  checked at a specific moment, e.g. "launch permission at the moment of firing").

  ## 2026-10-26 update — explore run, behaviour settled

  `/explore` ran 2026-10-26: `plans/bl-b67-atgm-run/explore-notes.md` (the user's words, verbatim)
  **now governs where it differs from this entry.** In short:

  - **"Target selection is now harder" is struck** (*"Elevation - drop"*): `BL-14`'s `select`/`step`
    never used elevation, so the missing elevation readout costs selection nothing.
  - **Missile data: Wikipedia figures accepted** (*"Wikipedia is good enough approximation"*) — the
    `db_weapons*.lua` read is no longer owed.
  - **`RELATIVE_DIRECTION_SIGMA_DEG` stays `0.0`** for this run. Always a single unit, never a
    cluster — so the aim point must be one unit's position, not a cluster centroid.
  - **Launch** = pilot's launch button **and** loadout −1 (both; jettison is not a launch).
    **Impact** = the launched missile's object leaving the DCS object list, any cause.
    Damage reporting is a later stage. The missiles are radio-guided.
  - `engage … missiles` = ATGM run. After impact: keep tracking, select next missile. Last one gone:
    *"No more missiles"*, keep tracking for guns/rockets. Silence in flight; no range warnings at
    launch. End of run: missile selector OFF, OBSERV stays on. Selector touched only for an ATGM run.
  - **Mi-24P quirk:** cannon selected on the pilot's selector and OBSERV ON are mutually exclusive.
    What Petrovich does on a refusal is **deferred**.
  - **`[[BL-B63]]` is no longer a precondition** — `[[BL-B66]]`'s 2026-10-21 note dropped it once the
    AI-axis per-frame writes moved into Lua; the list above predates that.

  Still owed before a plan: args from the user (pylon selector, launch button, extra readers),
  desk recon (loadout read, launched-missile id), and `[[BL-B80]]` Flight A.

  Related: `[[BL-B64]]`, `[[BL-B66]]`, `[[BL-B65]]`, `[[BL-B63]]`, `[[BL-B62]]`, `[[BL-14]]`,
  `[[BL-B90]]`.

  ## 2026-11-17 — missile launch/impact triggers are this entry's `atgm-*` ones

  The user asked for effector triggers `missile-launch` and `missile-hit` alongside new
  `attack-run-start`/`attack-run-start-missiles`/`attack-run-stop` (those three shipped on their
  own, fired from attack-run edges). For the missile two: *"leave missile-* out for now, they are
  same as the atgm-* ones"*. Asked whether `missile-hit` is the same moment as this entry's planned
  `atgm-impact` (the missile's flight ended — the code cannot tell hit from miss): *"yes"*. So no
  second set: Stage 6's `ATGM_IMPACT` is that trigger, and a launch trigger, if wanted, belongs with
  Stage 5's `OwnWeaponTracker`.

## Cleanup 2026-12-02

**Text correction.** The batch-B draft is no longer on `feature/bl-b67-batch-b`: it was merged to `main` as WIP on 2026-11-28 (`71fb2e15`, *"partial Stages 5-7 (WIP, untested, unreviewed; DoD skipped by user direction 2026-11-28)"*), and that branch and its worktree are gone. `body.py` now calls `decide_atgm_run`. Still owed: Stage 6/7 tests and the Stage 8 flight, so `[~]` stands.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
