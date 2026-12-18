# Body Layer — Backlog

The backlog index for this subproject. Split out of `body-layer/ROADMAP.md` on 2026-09-27 and
converted to one file per entry on 2026-10-09. **`body-layer/ROADMAP/body-layer-roadmap.md`
remains this subproject's source of truth for milestone status; this list is its backlog and
nothing else.**

The 2026-09-27 split was not cosmetic, and the reason still holds for the per-entry split that
replaced it. Both files are in the knowledge-graph corpus, whose semantic extraction cache is
keyed per file on content, so *any* edit re-extracts the whole file through an extraction
subagent. `ROADMAP.md` was ~21,900 words — 11,700 of stable milestone history plus 8,600 of
backlog that changes almost every merge — so adding one backlog line re-billed the milestone
history too. Apart from the cost, 1,900 lines was more than anyone wanted to scroll to find an
open item. Per-entry files take that argument to its conclusion: editing one backlog item now
re-extracts one item.

Item IDs are unchanged and stay `BL-B<n>`; see root `CLAUDE.md`, "Backlog Management", for the
never-reuse rule. A new one takes the next unused number; numbers are never reused or renumbered,
`[x]` items included. **Read the highest existing number rather than counting items** — the
mechanical check is now a directory listing:

```sh
ls body-layer/ROADMAP/ | grep -oE '^BL-B[0-9]+' | sort -V | tail -1
```

Entry files live in `body-layer/ROADMAP/` alongside this subproject's milestone and work-item
entries, distinguished only by the `-B` in their ID — see `docs/DOC_CONVENTIONS.md` for the
directory layout, ID scheme and link form this follows. The index carries links and titles only;
status lives on each entry, so this list cannot drift out of sync with it.

**Listed in numeric ID order, not document order.** The ID is the primary handle for a backlog
item — it is what a commit message, a plan or a sortie debrief cites — so a reader arriving with
an ID in hand finds it by scanning rather than by searching. (The source file's own order had
`BL-B30` and `BL-B31` ahead of `BL-B29`, which numeric order quietly repairs; nothing was
renumbered.)

Find the open ones with `grep -l '#status/open' body-layer/ROADMAP/BL-B*.md`, and the rest of the
status vocabulary in `docs/TAGS.md`.

## Items

- [[BL-B1]] — Threat-database follow-on extraction
- [[BL-B2]] — `OP_SRSAM`'s internal range spread
- [[BL-B3]] — Class-level threat rollup joined 3 of ~19 rows
- [[BL-B4]] — `alt_ok` has no hysteresis counterpart
- [[BL-B5]] — Two non-blocking hardening items from watch-reporting
- [[BL-B6]] — `OP_LRSAM` folded into the air-defence command classes
- [[BL-B7]] — F10 radio-menu command input
- [[BL-B8]] — F10 command vocabulary and ownship-relative sectors
- [[BL-B9]] — F10 Watch Nearest reply in contact-report format
- [[BL-B10]] — Movement detection
- [[BL-B11]] — Threat-based report prioritisation
- [[BL-B12]] — Coalition/IFF for contact reports (done 2026-12-16, both batches, `#needs-flight`; follow-ups BL-B163/B164/B165)
- [[BL-B13]] — Own perception end-to-end, dropping DCS ambient detection
- [[BL-B14]] — Contact report fine tuning
- [[BL-B15]] — Petrovich's voice has no character
- [[BL-B16]] — Cross-channel contact duplication
- [[BL-B17]] — `certainty`/classification fusion is last-writer-wins
- [[BL-B18]] — Overlay clips its last line at 420×200
- [[BL-B19]] — Overlay has no dismiss affordance
- [[BL-B20]] — Sector coverage
- [[BL-B21]] — More frequent glances at a watched contact
- [[BL-B22]] — Pull-only briefing-derived belief
- [[BL-B23]] — `ContactStore` never pruned
- [[BL-B24]] — Ambiguous reacquisition candidates after a long gap
- [[BL-B25]] — Merge-echo predicate evaluated at the wrong tick
- [[BL-B26]] — Group member facts gathered three times per tick
- [[BL-B27]] — `say again` fires on unaddressed cockpit speech — **DROPPED 2026-10-16**: incorrect STT, not unaddressed speech — a different problem
- [[BL-B28]] — `report right` is not recognised
- [[BL-B29]] — `cancel all` is not in the vocabulary
- [[BL-B30]] — The poll loop runs at ~0.7 Hz against a specified 5 Hz
- [[BL-B31]] — Nothing notices when the live LOS feed is absent
- [[BL-B32]] — `POST /speak` synthesizes TTS inside the poll body
- [[BL-B33]] — Five sequential HTTP GETs with no connection reuse
- [[BL-B34]] — Stale "5 Hz" docstrings
- [[BL-B35]] — Unbounded `response.read()` on peer HTTP calls
- [[BL-B36]] — Speech-log retention, declined
- [[BL-B37]] — Four `assert`s doing real runtime work
- [[BL-B38]] — Two loops still walk every contact ever founded
- [[BL-B39]] — A log that disabled itself reads as one that stopped
- [[BL-B40]] — The last 1.6× of `group_salient_ids`' hoist
- [[BL-B41]] — Callout keeper elected per contact, suppressing per event
- [[BL-B42]] — The LOS sightline cap binds over a dense city
- [[BL-B43]] — Drop `PLAYER_BUBBLE` rows from the detection trace
- [[BL-B44]] — Remove the detection lines below the eyesight graph
- [[BL-B45]] — The `"Safe from <threat>"` close-out call
- [[BL-B46]] — `logger`'s own logger propagates
- [[BL-B47]] — `_is_air_defence` cannot recognise a class-level SAM
- [[BL-B48]] — Infantry is an unbounded cohesion bridge between non-infantry contacts
- [[BL-B49]] — A narrow `report` query is priced as `report_all`
- [[BL-B50]] — Group callout suppression is defeated by any two alternating lines
- [[BL-B51]] — Three copies of the air-defence class set, one drift guard
- [[BL-B52]] — The wake word strips the slots off a `report` command
- [[BL-B53]] — The *what* slot takes seven singular words, and the user's own examples miss
- [[BL-B54]] — `report six o'clock` answers about eight o'clock
- [[BL-B55]] — Position uncertainty is optic-blind, and the 9K113 slice depends on it
- [[BL-B56]] — A fourth copy of the air-defence vocabulary, outside the new guard
- [[BL-B57]] — A class-level installation belief gets a non-zero plausible speed
- [[BL-B58]] — A within-group fold's position drift can widen a cluster enough to absorb an unrelated contact
- [[BL-B59]] — The same fold drift that absorbs an unrelated contact also evicts a real member
- [[BL-B60]] — A misclassified fast mover is now tracked worse than before the fold-displacement bound
- [[BL-B61]] — `group_matches` test 4 cannot tell kinds apart at class level (5th `BL-B47`-family occurrence)
- [[BL-B62]] — The ownship-relative observation channel is general, and only `BL-14` uses it
- [[BL-B63]] — A selective fast lane for ownship telemetry and the currently-selected target
- [[BL-B64]] — the 9K113 sight, entry 1 of 3: perception (spec at `docs/concept/9K113.md`)
- [[BL-B65]] — weapons safety circuit switch — folded into [[BL-B66]] 2026-10-21
- [[BL-B66]] — the 9K113 sight, entry 2 of 3: effectors — power-up, OBSERV, safety bar (slew loop split to [[BL-B80]])
- [[BL-B67]] — the 9K113 sight, entry 3 of 3: the ATGM attack run
- [[BL-B68]] — belief survives a DCS mission restart, because nothing resets it `[>]` deferred
- [[BL-B69]] — the object-permanence shortcut skips the spatial gate with no distance check
- [[BL-B70]] — attack-run guidance: what to say and when (2026-10-15 sortie §1/§2/§4/§8/§9)
- [[BL-B71]] — the least-capable-optic guidance ladder (2026-10-15 sortie §6/§7)
- [[BL-B72]] — a firing unit gives itself away, out to the player bubble (detection only)
- [[BL-B73]] — gun fire makes its firer visible out to the player bubble
- [[BL-B74]] — a SAM launch's smoke trail shows where the launcher was
- [[BL-B75]] — smoke and flare markers as emitters, if DCS exports them `[>]` deferred
- [[BL-B76]] — `", obstructed"` has no live caller: `live_los_clear` is never `False`
- [[BL-B77]] — One hedge, two registers: the group line's hardcoded `"A couple of contacts."`
- [[BL-B78]] — `speech.py`'s module docstring still documents the pre-brevity hedge register
- [[BL-B79]] — `remember_location`'s `label` needs a bound before any dispatcher calls it
- [[BL-B80]] — the 9K113 slew loop: pointing the sight on the player axis (split from [[BL-B66]])
- [[BL-B81]] — radio check: an ordinary command whose answer proves intercom and Petrobrain are up
- [[BL-B82]] — no scanning before takeoff, replacing the on-ground silence default
- [[BL-B83]] — idle 9K113 searches the mission objective area when in range (deferred: no objective datum at runtime)
- [[BL-B84]] — 9K113 search depth adapts to terrain (deferred; perception already handles LOS per look)
- [[BL-B85]] — a contact stuck at `presence` forever can fully starve the sight's search cycle
- [[BL-B86]] — above ~3.6–4 km AGL the sight's idle search cycle goes fully idle — **DECLINED 2026-10-25**: outside the operating envelope
- [[BL-B87]] — `_pending_positional_replies` has no size bound, unlike every other queue in this codebase
- [[BL-B88]] — `join_voice_latency.py` crashes whole on one malformed JSONL line
- [[BL-B89]] — 9K113 scanning procedure: points of interest, not band sweeps (done, merged `92da214a`)
- [[BL-B90]] — configurable cockpit effector sequences: named registry + per-trigger sequence files (after [[BL-B80]])
- [[BL-B91]] — effector-registry TOML renderer did not escape control characters in free-text fields (fixed)
- [[BL-B92]] — `test_connection_reporter_*` tests order-dependent under pytest-randomly (fixed, merged `27f9821f`)
- [[BL-B93]] — `test_tuning.py` autouse fixture leaves the tuning registry empty for later tests
- [[BL-B94]] — named, checked catalogue of state params (light level as the example) `[>]` deferred
- [[BL-B95]] — event-driven behaviour scripting in Lua (was: behaviour trees) `[>]` deferred; speech-command slice promoted to [[BL-17]] 2026-11-17
- [[BL-B96]] — crew pipeline by default: no mode flags, F10 and overlay removed, `logger` → `body` (done, merged `af9254d5`)
- [[BL-B97]] — attack-run LOS: "eyes on" means line of sight, and "where is it?" (2026-10-24 sortie F2/F3)
- [[BL-B98]] — 9K113 sight returns to dead-ahead after a glance-away instead of staying at its last position (done, folded into BL-B89)
- [[BL-B99]] — Petrovich POV debug view: optic FOV and detections in angle space (done, merged `7796206d`)
- [[BL-B100]] — a wake-prefixed question still defeats `parse_utterance`'s own grammar (found during `[[AA-B7]]` DoD, 2026-10-25)
- [[BL-B101]] — terrain avoidance from flight-path elevation while Petrovich flies (deferred, split from [[BL-16]])
- [[BL-B102]] — "that"/"it" in a command means the contact Petrovich last talked about (done, merged `3a9a1a18`, needs flight)
- [[BL-B103]] — stop reading ED's AI Helper target list; contacts come from our own perception model only
- [[BL-B104]] — ground contacts are on the ground: position from perceived bearing+depression meeting the unit's ground height, not a guessed range (bug, 2026-10-30)
- [[BL-B105]] — widen `group_matches` test 5's displacement bound to both sides, now unblocked by `Group.movement_state` (filed 2026-10-30, from `[[BL-B104]]` Stage 8)
- [[BL-B106]] — async speech: the mouth never blocks the eyes and arms (done 2026-11-12, needs flight)
- [[BL-B108]] — relative-distance grouping: stable, shared range error and a near-circular merge zone, so two groups on one bearing stay two and one group stays one (2026-10-31, `plans/relative-distance-grouping/`)
- [[BL-B109]] — callout wording for a second group on the same bearing, e.g. "second group, beyond" (split from `[[BL-B108]]`)
- [[BL-B110]] — expected-area check: per-sector scan and never-less-certain fold shipped; Stage 2 trigger not built (honest numbers), rest moved to `[[BL-B111]]` (done 2026-11-10)
- [[BL-B111]] — expected-area look: point line-of-sight query through the LOS Hook, then look at a remembered group's area and say "now at …"/"gone" (done 2026-11-11, needs flight)
- [[BL-B112]] — motion-aware contact certainty: a stationary unit stays tracked; lost stays time-based, now written to mission memory (done 2026-11-12, needs flight)
- [[BL-B113]] — same-optic re-sighting splits one group ~10% of the time; gate S shape off, cause open (deferred until seen in missions)
- [[BL-B114]] — merge-echo callout rule silences real second groups the gate split (63–73% unannounced eye→eye); narrowed by `[[BL-B111]]` to the cannot-look remainder; deferred until seen in missions
- [[BL-B115]] — kneeboard read-back: consult mission memory for the local map page (sector entry, phase change); split from `[[BL-B112]]`
- [[BL-B116]] — body resource arbitration: eyes/hands/mouth as declared resources; finish the look, pilot first, queue ≤~5 s else "stand by", "unable" only in attack run (concept in `PETROBRAIN_RUNTIME.md`)
- [[BL-B117]] — BL-16 sub-item: AI wheel's parked flag and overlay fields not reset on `LuaExportStop` (lands in AC-B12's AI-wheel module, beside AC-B13)
- [[BL-B118]] — BL-16 sub-item: set the operator altimeter's pressure to the mission's QNH at mission start, a self-calibrating closed loop on device 42's baro knob (DoD-PASSED, merged `10c32d91`, `#needs-flight`, `plans/bl16-qnh-mission-start/plan.md`)
- [[BL-B120]] — `altimeter_qnh_sync`'s QNH clamp stays bounded for NaN/±Infinity only by accident of `min`/`max` argument order, not a designed `math.isfinite` guard — low probability/impact, found in `[[BL-B118]]`'s security deep analysis
- [[BL-B119]] — effector sequence rows speak their `petrovich-says`; hard-coded observ/weapons readbacks removed (DoD-PASSED, merged `18f73b09`, `#needs-flight`)
- [[BL-B121]] — same-poll pending-restart may speak a speaking sequence row's line twice; not reachable by any sequence shipped today, closes before a multi-row speaking sequence lands
- [[BL-B123]] — pilot and copilot seats: Petrovich takes the other seat, with that seat's abilities (9K113 copilot only; no optic while he flies) (DoD-PASSED, merged, `#needs-flight`; rear-seat cockpit mask measured and done 2026-12-13)
- [[BL-B124]] — light level and weather change what Petrovich can perceive (own ID for the section filed inside BL-B22) (Stages 1–5 DoD-PASSED, `#needs-flight`; Stage 6/explosions split to `[[BL-B136]]`)
- [[BL-B122]] — a rejected/failed `ai_pilot_goal` write is marked sent and never retried; found in BL-16 Stage P2's security deep analysis, not blocking that merge
- [[BL-B125]] — rule engine's instruction-count budget is counted in `debug.sethook` hook firings, ~1000× the real VM instruction count the named constants suggest; found in `[[BL-17]]` Stages 0/1b/2's security deep analysis, not blocking that merge
- [[BL-B126]] — `PUT /rules`/`/transcribe` have no cap on body size or rule-list length; pre-existing posture inherited by a new endpoint; found in `[[BL-17]]` Stages 0/1b/2's security deep analysis, not blocking that merge
- [[BL-B127]] — `effector.write` is not coupled to the calling rule's category/seat; deferred by the user (rule writer's responsibility for now); found in `[[BL-17]]` Stages 3a–4 security analysis
- [[BL-B128]] — `drain_pending_rule_dispatch`'s unconditional clear can drop a concurrent REPL-thread hold; low probability, the pilot repeats; found in `[[BL-17]]` Stages 3a–4 security analysis
- [[BL-B129]] — Speech word fixes from the Stage 3c corpus bench: altitude-only wording, numbers, fuzzy numeric slots, "alright" → "right" (done, merged to `main` 2026-11-18; `#needs-flight`)
- [[BL-B130]] — Whisper prompt over the 224-token cap fails loud, naming the dropped words (BL-17 follow-up) (done 2026-12-17, `#needs-flight`; prompt fitted in tokens, IRSA letters go first)
- [[BL-B131]] — Recording/bench phrase list generated from the rule files (BL-17 follow-up)
- [[BL-B132]] — Readable cockpit args (lamps, gauges, rotor RPM) in the switch reference
- [[BL-B133]] — Petrovich does not start talking while the player keys ICS or RADIO
- [[BL-B134]] — One readback rule for every command: "stand by", then confirm on execution
- [[BL-B135]] — Guard non-finite floats at aircraft-layer wire boundaries (telemetry `received_wall_clock_s` and siblings)
- [[BL-B136]] — Explosions as a night light source (split out of `BL-B124`)
- [[BL-B137]] — `mission_clock` NaN/Infinity silently forces full daylight, not an error (third instance of `BL-B135`'s gap, found in `BL-B124`'s security deep analysis) (done, closed 2026-11-25 on `feature/bl-b124-light-level`)
- [[BL-B138]] — Weather (fog, precipitation, cloud, visibility) changes what Petrovich can perceive (split out of `BL-B124`, light level done, weather deferred by the user)
- [[BL-B139]] — Mode 2 recovery must change the set altitude/speed so DCS AI reacts (step down then back when already at target)
- [[BL-B140]] — Mode 2 "speed 250" resolves to MAX instead of the 250 step
- [[BL-B141]] — One mission-wide running number for every command to the aircraft layer (BL-16 sub-item)
- [[BL-B142]] — Mode 1 deceleration pitch profile like the pilot's (BL-16 sub-item, contingent)
- [[BL-B143]] — Petrovich knows the mission waypoints (Mission Interpreter route) as reference points for scanning, marks and later "fly to"; no next-waypoint tracking — [x] done, merged `edf8381a` (2026-12-13), `#needs-flight`
- [[BL-B144]] — Mode 1 hover commands: hold, translate, move up/down, pedal turn at hover (goal-check questions answered 2026-12-16; Architect next)
- [[BL-B145]] — Yaw-coupled regression for the controllability-first mechanism (BL-16 sub-item)
- [[BL-B146]] — Mode 1 right break is wobbly (BL-16 follow-up, deferred by the user)
- [[BL-B147]] — Split mode 1's `law_update` before the Lua 5.1 local limit (BL-16 follow-up, before the next law amendment)
- [[BL-B148]] — Watch: one 500 → 300 m descent went to 40 m AGL on sortie 13, not reproduced (BL-16, reopen only if it recurs)
- [[BL-B149]] — Terrain descent bound reacts to a small ground step far ahead, slowing a routine descent (BL-16, after the next flight)
- [[BL-B150]] — Mode 1 breaks at ~250 km/h end in an uncommanded pitch-up to ~45°, then a dive (after BL-16 merges, queued last)
- [[BL-B151]] — Group mode 1's module-level `fc_*` state before the Lua 5.1 local limit (BL-16 follow-up, after merge)
- [[BL-B152]] — Mode 1: take-time reads and raw-rate magnitude, finite-but-implausible values that can still reach a stick (BL-16 follow-up, after merge)
- [[BL-B153]] — "Launch": Petrovich presses the operator's launch button; a testing aid that became a required command (done, flown)
- [[BL-B154]] — Mode 1: one flight law from the required changes, instead of a stack of rules (done, merged 48a1ba50, #needs-flight)
- [[BL-B155]] — Say a location aloud as a snail reference (Petrovich and the player, voice recognition), later stage
- [[BL-B160]] — Seat-change sequences as a Lua rule that checks who has the controls (a seat change while he flew lost the aircraft, BL-B154 card 12) — REJECTED 2026-12-18 (user); rule half done by BL-B161, trace points at DCS/write path
- [[BL-B162]] — Remove the one flight law's stage on/off switches (BL-B154 U117, after the merge)
- [[BL-B163]] — "Hostile" for enemy fighters, once aircraft have an identification class (deferred from BL-B12 Stage 7)
- [[BL-B164]] — Score IFF verdicts against DCS truth in the belief/truth log (deferred from BL-B12 Stage 5; needs coalition in the detection trace)
- [[BL-B165]] — "Hostile" spoken for a unit firing at friendlies; "tracking us" (deferred from BL-B12 Amendment 3; needs shot target side)
- [[BL-B166]] — Voice command repair: a half-matched long command stays open, Petrovich asks for the missed part (no "say again" loops) (done 2026-12-17, `#needs-flight`)
- [[BL-B167]] — "Set mark, bearing …, distance …" from own position
- [[BL-B168]] — Target selection forms the pilot actually says; default to the most dangerous unit in the group (done 2026-12-17, `#needs-flight`)
- [[BL-B169]] — 9K113 on a scanned mark when OBSERV is on; "Recommend observ on" otherwise (split from BL-20) (done 2026-12-17, `#needs-flight`; one scan drives all optics)
- [[BL-B170]] — "look <where>" within ~10–13 s of "observ on" sweeps before the gyros align (from BL-B169); also a racy poll-loop test
- [[BL-B171]] — Garbled short commands act on the likely match (rules one word off, phrases by sound, hour by ear), "which one?" on ties, "mark them" (done 2026-12-17, `#needs-flight`)
- [[BL-B172]] — "scan / target / engage boresight": within the pilot's HUD limits, BL-B168 ranking inside the box (done 2026-12-18, merged `dd9de9d7`, `#needs-flight`)
- [[BL-B173]] — One ordered voice pipeline for every command: typed values → exact pattern → fuzzy structure → brain small-model template pick (umbrella; work in BL-B171, BL-B174)
- [[BL-B174]] — Step 4: brain small model picks the command a garbled transcript meant from filtered templates; acts; model loads at take-off (done 2026-12-18, `#needs-flight`)
- [[BL-B175]] — Whisper vocabulary that keeps fitting the 224-token cap: channel profiles, mode-ordered tiers, digits in pass 1, IRSA in a templated second pass, flight clips + speech-log measurement (queue position not set)
- [[BL-B176]] — Brain template pick gets the last few commands as context, only if BL-B174's picks still miss (deferred, conditional)
- [[BL-B156]] — mark_geometry's UTM round-trip has no isfinite/range guard of its own; correct today only because an unrelated bound comparison happens to reject NaN/Inf (BL-19 security deep analysis) (done, `feature/bl19-set-mark` review-fix round 3)
- [[BL-B157]] — "say again" repeats the last message the pilot heard in full at ICS press (first build done 2026-12-12, `#needs-flight`; "heard in full" determination split to BL-B158)
- [[BL-B158]] — "say again": know which message the pilot heard in full at ICS press (split out of BL-B157, later)
- [[BL-B159]] — Set Mark stores DCS terrain elevation at the mark (in progress, `feature/mark-ground-elevation`)
- [[BL-B161]] — Lua trigger rules: `when.trigger`, `effector.sequence()`/`execute`, `param.*`; three `.md` switch tables moved to `switches.lua` (done 2026-12-15, `#needs-flight`)

**Brain-layer backlog items moved out of this index on 2026-10-17** (user direction: *"Put brain
milestone and backlog items under brain layer in folder. Same logic as other layers."*). `BR-B1`,
`BR-B2` and `BR-B3` now live in `brain-layer/ROADMAP/`, indexed by
`brain-layer/ROADMAP/brain-layer-roadmap.md`, and the two `BR-B` / `BL-B` sequences are
independent. This directory holds `BL-`, `BL-B` and `BL-W` only — which is also what makes a
prefix-agnostic mint safe to get wrong here now, rather than merely documented as dangerous.

## Two entries worth knowing about before you read them

- **`BL-B23` carries two records, both verbatim.** Its entry file was created by the Stage 2
  conversion of `body-layer/ROADMAP.md`, which had its own `BL-B23` row, and Stage 3 then appended
  `body-layer/BACKLOG.md`'s own copy of the same item. The two agree on every fact and each holds
  material the other does not; the entry opens with a note saying so. It is the only entry in this
  directory that was reconciled rather than simply extracted.
- **`BL-B34` carries two checkbox blocks, and the second is its own superseded text.** The source
  file held `BL-B34` (resolved) immediately followed by a block headed `BL-B34 (original text)` —
  the same ID twice, deliberately, because the resolution contradicted the original finding's
  premise. Since the filename is the ID alone, both blocks live in `BL-B34.md`, in source order,
  with their original checkbox states (`[x]` then `[ ]`) untouched.
