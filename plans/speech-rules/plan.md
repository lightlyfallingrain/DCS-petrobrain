# BL-17 — Spoken commands as Lua rules: current state

Lua chooses **what** happens on speech and triggers, including action order and readbacks. Python implements **how**, including target selection, matching and validation. Leave existing effector sequences unchanged, including BL-B160 pending separate follow-up.

1. Relative scans (four IDs, six phrases). Verify reuse from triggers, cancellation, refusals and recognition.
2. Crew, dialogue and weapons commands.
3. Bearing, clock and boresight scans and reports.
4. Watch, follow, targeting, identification and engagement.
5. Retire remaining legacy matching and verify recognition including BL-B174 before BR-2. Done with BL-B131 (merged on self-review 2026-12-21); routing and cancellation review findings left as they are.

- Goal: move remaining existing deterministic commands to Lua rules; code retains parsing, matching and exposed actions. Preserve existing behaviour and wording unless explicitly changed.
- Existing rule interfaces and conventions: `body-layer/config/rules/README.md`, current code/tests. Check BL-B174 recovery per family.
- Stages 0/1b/2, 3a/3b/3d and 4 are merged. Stage 1a rename and Stage 3c are deferred; don't silently revive them. Multiple patterns per rule have their own sibling plan.
- Initial inventory in audio-adapter vocabulary spans 70 tokens including routing, compass and clock variants. BR-2 uses rule IDs only after this work.
- Authoritative latest decisions: BL-17, X-T33, BL-B160, relevant code and user feedback. Earlier accepted decisions below are retained for traceability; later user decisions override them.
- Complete earlier design and rationale: `git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/speech-rules/plan.md`. Do not copy its completed stages into the new plan.

### Stage 5: accepted expectations (user, 2026-12-21)

- Workflow: non-agentic, self-review only.
- Rules: `cancel_task`, `cancel_scan`, `cancel_watch`, `launch`, `point`, `where_is_it`, and "mark it/that" into `mark_target`. `say_again`, `cancel_nevermind` and the wake word stay in code as routing words.
- Near-misses that sound like the command word still act. User: *""stop what" is close to "stop task" and so ok to act. "candle task" is close to "cancel task" and so ok to act. That is why the fuzzy matching exists."*
- A word that does not sound like the command word must not stand in for it. User: *""tank left" is similar to "scan left", where 'tank' is no command and 'scan' is so scanning left is appropriate. … "trucks two o'clock" -> this too is missing the command word and is not actionable. "scan" would be clear, but "trucks" is nowhere near "scan" phonetically."* Today the rule matcher acts on "trucks two o'clock" as `scan_clock_2` (verb ratio 0.20; "two o'clock" carries the score).
- "range two o'clock" and "change left" keep acting as scans. User: *""range" and "change" are close enough to pass as "scan"."* Bar: `tank`/`range`/`change` pass for `scan` (ratio 0.44–0.60); `trucks` (0.20) does not.

### Stage 5: design (baseline `288dd3e3`)

End state: every command is a rule; code keeps only routing words.

```
transcript ─► wake word ──────────────► addressed → brain
           ─► routing words (code) ────► say_again / cancel_nevermind
           ─► rules: exact → fuzzy → sound ─► token
           ─► nothing ─► BL-B174 pick over rule candidates
```

**5a: port** (batch 4 pattern: `_command_action` over the existing handler; dispatch gates stay keyed on the unchanged token; patterns = today's phrases; readbacks unchanged via `speak()`).

| Rule id | File | Action | Slot |
|---|---|---|---|
| `cancel_task`, `cancel_scan`, `cancel_watch` | `tasks.lua` (new) | `task.<id>()` | — |
| `launch` | `crew.lua` | `crew.launch()` | — |
| `point` | `scans.lua` | `point.look()` | `point_filters` (today's `_parse_point_slots` and rejects) |
| `where_is_it` | `targeting.lua` | `target.where_is_it()` | `referent_filters` (today's parser) |
| `mark_target` "mark it/that" | `marks.lua` | existing | `referent_filters` |

**Package with BL-B131** (user, 2026-12-21: *"Queue BL-B131 right after these changes. Consider both together as package. BL-17 stage 5 and BL-B131 together must bring the functionality."*). After 5a the old matcher resolves only the routing words; what remains is phrase data duplicating rules.

**5b: command-word bar** (done): a repaired command (likely or sound step) acts only if one of the first two heard words sounds like its command word (spelling or consonant skeleton >= 0.4, `LIKELY_COMMAND_WORD_FLOOR`); a tie still asks. Dead verb constants go.

**BL-B131 (done)**: every command phrase lives once, in the rule files.

- Runtime: the adapter builds sound templates, anchor and prompt words and pick candidates from the installed rules (`PUT /rules`). `PHRASES` becomes the routing words only (say again, never mind, wake word); the legacy pipeline becomes their matcher. The rule-vs-legacy tie-break and `legacy_probe` become a rule-vs-routing-word collision check.
- Hand-kept phrase lists (`_retired_phrase`, `_direction_phrase`) become generic: trailing "petrovich" dropped before rule matching; an exact rule pattern that a gate rejects never falls through to sound or picks.
- Offline: `check_rules.py --dump-rules FILE` writes the `PUT /rules` JSON (sorted by id; rule files carry no order). `record_corpus` and `phrase_bench` read it: the recording list is `generate_samples` per rule, diffed against the corpus folders. `stt_bench` retired (superseded by `phrase_bench`).
- Sound recovery covers every all-literal rule wording; one-word patterns never take the fuzzy step ("be careful" no longer cancels).
- Whisper prompt is built from the installed rules at each push: crew rule words, then routing/digit/slot words, then flight-mode rule words.
- Tests: `audio-adapter/tests/fixtures/shipped_rules.json`, a dump of the shipped rules, replaces the hand mirrors (`direction_rules`, `targeting_rules`, `ported_rules`); body-layer checks fail when it is stale.
- Behaviour: a command whose rule file failed to load is unknown words, no longer fenced by a hand list; the load failure is already loud (fail loud, not recover).

**Verify (whole package)**: every pre-port phrase routes as before; near-miss list as tests; command map regenerated. Whisper bench (`tools/phrase_bench.py`, D_tiered, small.en), ok / WRONG:

| Corpus | Before | New matcher, old prompt | Shipped |
|---|---|---|---|
| `bl17-stage3c` | 137 / 7 | 137 / 6 | 137 / 5 |
| `raw` | 224 / 4 | 224 / 3 | 215 / 7 |

The matcher passes the gate; the loss is whisper hearing differently under the rule-built prompt word order (the old order came from the deleted phrase table). User 2026-12-21: merge as it is; prompt order may not come from code lists or Lua file order. Rulings per clip and the follow-up (computed sound comparison, accent-tolerant): `[[AA-B11]]`, queued next. Flight checks agreed: "scan ahead", "scan full", "report three o'clock".

### Decisions Requiring User Input

All answered. Verbatim wording and full rationale: `git show 52d8007f:plans/speech-rules/plan.md`.

| U | Decision (user) |
|---|---|
| U1 | Fast path is fixed wording: *"to get the deterministic (=fast) path, I use fixed wording"*; loose speech goes to the brain. |
| U2 | Numeric directions are typed, always three digits, any value, no checksum. |
| U3 | Bearing relative, heading compass; magnetic/true per existing code. Renaming rejected 2026-11-18 (Stage 1a/10): existing wording stays. |
| U4 | Each rule writes its own readback. |
| U5 | Target choice stays in code; `nil` → "no contact". |
| U6 | All commands move, grouped into files by what they do. |
| U7 | lupa approved; audience the user now, any user later. |
| U8 | Structure first, port one or two, flight test, then port the rest in stages. |
| U9 | "scan/report bearing NNN" is relative, plain readback. |
| U10 | Two rules claiming the same wording: both disabled, one spoken warning. |
| U11 | Rule files reload at mission restart. |
| U12 | First port runs on AI-overlay flight. |
| U13 | Every rule-file failure is logged and spoken as "action file error". |
| U14 | Marks are numbered, append-only, referenced by spoken number. |
| U15 | Marks relative to known points and map features ("from waypoint 1, heading 015, 3.5 km"; "village at 2 o'clock"). |
| U16 | Map-feature marks come from the world model: nearest match to ownship in that clock sector, clock from the nose at PTT release. |
| U17 | Command surface renamed first, internal rename later; both since rejected (U3). |
| U18 | Rule files are edited in place in `body-layer/config/rules/`. |
| U19 | `when.speech` category is a required positional argument. |
| U20 | `RULE_GATE_HOLD_TIMEOUT_S` 5.0 s (1.0–15.0 s), tunable. |
| U21 | A second held command replaces the first silently. |
| U22 | Flight readbacks may cut off a routine callout while he flies. |
| U23 | A narrowed whisper hint ships only with zero new unsafe-command errors and zero lost "unable, &lt;reason&gt;" answers. |
| U24 | Failing rule-originated effector writes: no change until a ported command shows the gap. |

Multiple patterns per rule (D21–D25, U25): `plans/speech-rules/plan-multi-pattern.md`.
