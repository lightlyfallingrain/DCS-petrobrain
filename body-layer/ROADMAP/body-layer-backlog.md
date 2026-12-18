# Body Layer — Backlog

## Open / in progress

- [[BL-B1]] — Threat-database follow-on extraction
- [[BL-B2]] — `OP_SRSAM`'s internal range spread
- [[BL-B3]] — Class-level threat rollup joined 3 of ~19 rows
- [[BL-B4]] — `alt_ok` has no hysteresis counterpart
- [[BL-B5]] — Two non-blocking hardening items from watch-reporting
- [[BL-B14]] — Contact report fine tuning
- [[BL-B16]] — Cross-channel contact duplication
- [[BL-B20]] — Sector coverage
- [[BL-B21]] — More frequent glances at a watched contact
- [[BL-B22]] — Pull-only briefing-derived belief
- [[BL-B24]] — Ambiguous reacquisition candidates after a long gap
- [[BL-B25]] — Merge-echo predicate evaluated at the wrong tick
- [[BL-B29]] — `cancel all` is not in the vocabulary
- [[BL-B33]] — Five sequential HTTP GETs with no connection reuse
- [[BL-B35]] — Unbounded `response.read()` on peer HTTP calls
- [[BL-B37]] — Four `assert`s doing real runtime work
- [[BL-B38]] — Two loops still walk every contact ever founded
- [[BL-B39]] — A log that disabled itself reads as one that stopped
- [[BL-B41]] — Callout keeper elected per contact, suppressing per event
- [[BL-B42]] — The LOS sightline cap binds over a dense city
- [[BL-B43]] — Drop `PLAYER_BUBBLE` rows from the detection trace
- [[BL-B44]] — Remove the detection lines below the eyesight graph
- [[BL-B45]] — The `"Safe from <threat>"` close-out call
- [[BL-B46]] — `logger`'s own logger propagates
- [[BL-B49]] — A narrow `report` query is priced as `report_all`
- [[BL-B50]] — Group callout suppression is defeated by any two alternating lines
- [[BL-B53]] — The *what* slot takes seven singular words, and the user's own examples miss
- [[BL-B54]] — `report six o'clock` answers about eight o'clock
- [[BL-B56]] — A fourth copy of the air-defence vocabulary, outside the new guard
- [[BL-B57]] — A class-level installation belief gets a non-zero plausible speed
- [[BL-B60]] — A misclassified fast mover is now tracked worse than before the fold-displacement bound
- [[BL-B61]] — `group_matches` test 4 cannot tell kinds apart at class level
- [[BL-B80]] — The 9K113 pointing loop: pointing the sight on the AI axis (in progress)
- [[BL-B67]] — The 9K113 sight, entry 3 of 3: the ATGM attack run (in progress)
- [[BL-B69]] — The object-permanence shortcut skips the spatial gate with no distance check of its own
- [[BL-B74]] — A SAM launch's smoke trail shows where the launcher was
- [[BL-B78]] — `speech.py`'s module docstring still documents the pre-brevity hedge register
- [[BL-B79]] — `remember_location`'s `label` needs a bound before any dispatcher calls it
- [[BL-B91]] — effector-registry TOML renderer does not escape control characters in free-text fields
- [[BL-B93]] — `test_tuning.py` leaves the tuning registry empty for later tests
- [[BL-B103]] — Stop reading ED's AI Helper target list
- [[BL-B105]] — Widen `group_matches` test 5's displacement bound to both sides, now unblocked by `Group.movement_state`
- [[BL-B109]] — Callout wording for a second group on the same bearing ("second group, beyond")
- [[BL-B115]] — Kneeboard read-back: Petrovich consults mission memory for the map page he is on
- [[BL-B116]] — Body resource arbitration: eyes, hands, mouth as explicit resources
- [[BL-B120]] — `altimeter_qnh_sync`'s QNH clamp holds NaN/Infinity safely only by accident
- [[BL-B121]] — Untested same-poll pending-restart double-speak for a speaking sequence row
- [[BL-B136]] — Explosions as a night light source
- [[BL-B122]] — A rejected/failed `ai_pilot_goal` write is marked sent and never retried
- [[BL-B125]] — Document/tighten the rule engine's real instruction-count budget
- [[BL-B126]] — `PUT /rules`/`/transcribe` have no cap on body size or list length
- [[BL-B128]] — `drain_pending_rule_dispatch`'s unconditional clear can drop a concurrent REPL hold
- [[BL-B131]] — Recording/bench phrase list generated from the rule files
- [[BL-B132]] — Readable cockpit args in the switch reference
- [[BL-B134]] — One readback rule for every command: "stand by", then confirm on execution
- [[BL-B135]] — Guard non-finite floats at aircraft-layer wire boundaries (telemetry `received_wall_clock_s` and siblings)
- [[BL-B138]] — Weather (fog, precipitation, cloud, visibility) changes what Petrovich can perceive
- [[BL-B139]] — Mode 2 recovery must change the set altitude/speed so DCS AI reacts
- [[BL-B140]] — Mode 2 "speed 250" resolves to MAX instead of the 250 step
- [[BL-B144]] — Mode 1 hover commands
- [[BL-B149]] — Terrain descent bound reacts to a small ground step far ahead (BL-16 sub-item)
- [[BL-B151]] — Group mode 1's module-level `fc_*` state before the Lua 5.1 local limit
- [[BL-B152]] — Mode 1: finite-but-implausible values that can still reach a stick
- [[BL-B155]] — Say a location aloud as a snail reference, Petrovich and the player both
- [[BL-B160]] — The seat-change sequences as a Lua rule that checks who has the controls
- [[BL-B162]] — Remove the one law's stage on/off switches
- [[BL-B163]] — "Hostile" for fighters: aircraft need an identification class first
- [[BL-B164]] — Score IFF verdicts against DCS truth in the belief/truth log
- [[BL-B165]] — "Hostile" spoken for a unit firing at friendlies; "tracking us"
- [[BL-B167]] — "Set mark, bearing …, distance …" from own position
- [[BL-B168]] — Target selection forms the pilot actually says; default to the most dangerous unit in the group (done 2026-12-17, `#needs-flight`)
- [[BL-B169]] — 9K113 on a scanned mark when OBSERV is on; "Recommend observ on" otherwise (split from BL-20) (done 2026-12-17, `#needs-flight`; one scan drives all optics)
- [[BL-B170]] — "look <where>" within ~10–13 s of "observ on" sweeps before the gyros align (from BL-B169); also a racy poll-loop test
- [[BL-B171]] — Garbled short commands act on the likely match (rules one word off, phrases by sound, hour by ear), "which one?" on ties, "mark them" (done 2026-12-17, `#needs-flight`)
- [[BL-B172]] — "scan / target / engage boresight": within the pilot's HUD limits, BL-B168 ranking inside the box (implemented 2026-12-18 on `feature/bl-b172-boresight`, `#needs-flight`)
- [[BL-B173]] — One ordered voice pipeline for every command: typed values → exact pattern → fuzzy structure → brain small-model template pick (umbrella; work in BL-B171, BL-B174)
- [[BL-B174]] — Step 4: brain small model picks the command a garbled transcript meant from filtered templates; acts; model loads at take-off (done 2026-12-18, `#needs-flight`)
- [[BL-B175]] — Whisper vocabulary that keeps fitting the 224-token cap: channel profiles, mode-ordered tiers, digits in pass 1, IRSA in a templated second pass, flight clips + speech-log measurement (queue position not set)
- [[BL-B176]] — Brain template pick gets the last few commands as context, only if BL-B174's picks still miss (deferred, conditional)
- [[BL-B156]] — mark_geometry's UTM round-trip has no isfinite/range guard of its own; correct today only because an unrelated bound comparison happens to reject NaN/Inf (BL-19 security deep analysis) (done, `feature/bl19-set-mark` review-fix round 3)
- [[BL-B157]] — "say again" repeats the last message the pilot heard in full at ICS press (first build done 2026-12-12, `#needs-flight`; "heard in full" determination split to BL-B158)
- [[BL-B158]] — "say again": know which message the pilot heard in full at ICS press (split out of BL-B157, later)
- [[BL-B159]] — Set Mark stores DCS terrain elevation at the mark (in progress, `feature/mark-ground-elevation`)
- [[BL-B170]] — "look <where>" said while the gyros are still aligning sweeps blind
- [[BL-B172]] — "Scan / target / engage boresight": the pilot points Petrovich with the nose
- [[BL-B173]] — One ordered voice-command pipeline for every command, ending in a brain template pick
- [[BL-B175]] — Whisper vocabulary that keeps fitting: channel profiles, tiers, a targeted second pass, measured from flights
- [[BL-B158]] — "Say again": know which message the pilot heard in full
- [[BL-B159]] — Set Mark stores DCS terrain elevation at the mark (in progress)

## Deferred

- [[BL-B11]] — Threat-based report prioritisation
- [[BL-B13]] — Own perception end-to-end, dropping DCS ambient detection
- [[BL-B17]] — `certainty`/classification fusion is last-writer-wins
- [[BL-B75]] — Smoke and flare markers as emitters, if DCS exports them
- [[BL-B83]] — Point the idle 9K113 at the mission objective area when it is within range
- [[BL-B84]] — 9K113 search depth adapts to terrain
- [[BL-B94]] — A named, checked catalogue of state params (light level as the example)
- [[BL-B95]] — Event-driven behaviour scripting in Lua
- [[BL-B113]] — Same-optic re-sighting splits one group ~10% of the time
- [[BL-B114]] — Merge-echo rule silences real second groups on a remembered bearing
- [[BL-B127]] — `effector.write` has no coupling to the calling rule's category/seat
- [[BL-B150]] — Mode 1 breaks at fast speed fail: pitch-up to ~45° on roll-out, then a dive
- [[BL-B176]] — Give the brain's template pick the last few commands as context (only if picks still miss)

## Closed IDs

[[BL-B169]], [[BL-B6]], [[BL-B7]], [[BL-B8]], [[BL-B9]], [[BL-B10]], [[BL-B12]], [[BL-B15]], [[BL-B18]], [[BL-B19]], [[BL-B23]], [[BL-B26]], [[BL-B27]]
[[BL-B28]], [[BL-B30]], [[BL-B31]], [[BL-B32]], [[BL-B34]], [[BL-B36]], [[BL-B40]], [[BL-B47]], [[BL-B48]], [[BL-B51]], [[BL-B52]], [[BL-B55]]
[[BL-B58]], [[BL-B59]], [[BL-B62]], [[BL-B63]], [[BL-B64]], [[BL-B65]], [[BL-B66]], [[BL-B68]], [[BL-B70]], [[BL-B71]], [[BL-B72]], [[BL-B73]]
[[BL-B76]], [[BL-B77]], [[BL-B81]], [[BL-B82]], [[BL-B85]], [[BL-B86]], [[BL-B87]], [[BL-B88]], [[BL-B89]], [[BL-B90]], [[BL-B92]], [[BL-B96]]
[[BL-B97]], [[BL-B98]], [[BL-B99]], [[BL-B100]], [[BL-B101]], [[BL-B102]], [[BL-B104]], [[BL-B106]], [[BL-B108]], [[BL-B110]], [[BL-B111]], [[BL-B112]]
[[BL-B117]], [[BL-B118]], [[BL-B119]], [[BL-B123]], [[BL-B124]], [[BL-B129]], [[BL-B130]], [[BL-B133]], [[BL-B137]], [[BL-B141]], [[BL-B142]], [[BL-B143]]
[[BL-B145]], [[BL-B146]], [[BL-B147]], [[BL-B148]], [[BL-B153]], [[BL-B154]], [[BL-B166]], [[BL-B168]], [[BL-B171]], [[BL-B174]], [[BL-B156]], [[BL-B157]]
[[BL-B161]]
## Current scope

The pilot points with the nose. The HUD field filters believed contacts.
BL-B168 ranks the candidates within it. Angular distance from the nose
does not determine priority.

See the [accepted decisions](../../plans/bl-b172-boresight/plan.md)
and [optional flight card](../../docs/acceptance/2026-12-18-bl-b172-boresight-card.md).
