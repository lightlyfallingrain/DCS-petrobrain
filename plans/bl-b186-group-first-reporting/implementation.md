# BL-B186 — Implementation (self-review, non-agentic workflow)

Revision `1b85c505`: `79a8b8ee` mechanism, `1b85c505` generated tuning defaults. Design as in `plan.md`.

## U-ID coverage

| ID | Decision | Where |
| --- | --- | --- |
| U1 | Look cap 15 s | `mapping_look.LOOK_CAP_S` (tuning 6–30 s), `look_resolved` |
| U2 | Danger at max range + 1 km | `contacts.DANGER_NEAR_MARGIN_M` (tuning 0–3000 m); leave at 1.5× |
| U3 | armor / infantry / vehicles; "Probably friendly" | `speech._friendly_broad_kind`, `_IFF_WORDS` |
| U4 | Doubles and +2 | `speech.group_grew_a_lot`, `GROUP_GROWTH_MIN_NEW_MEMBERS` (tuning 1–6) |
| U5 | Enemy word kept | `speech._group_lead` |

## Mechanism

- **Scheduler** (`callouts`): the first report opens a `MappingLook` with "looking". Covered lines are held, except danger and firing. Other first reports wait and age from the look's end. The whole report is spoken first when the look resolves.
- **Optics** (`optic_policy`): `deliberate_look_ids` start a binocular look at once, ignoring sector, wedge and budget, and then resume the paused sector. `deliberate_look_pending` feeds back. body.py wires both, one poll apart.
- **Danger** (`contacts`): envelopes are evaluated for every contact not believed friendly (pilot side, then held verdict). The entering line skips the watch gate and keeper suppression. It also counts as the contact's report.
- **Friendly briefed match**: `iff.briefed_callsigns`.

## Deviations

- Friendly group with nothing identified: no kind word, not "vehicles". "Vehicles" for dots would claim more than he saw.
- "Unobservable" ends a look through the optics' pending set, not a separate check.

## Tests

- Added: look lifecycle (hold, cap, waiting contact not lost, grow), danger preempting a look, unwatched danger with no look, gun beside a watched truck, near-envelope entry and leaving, friendly excluded, deliberate optics, wording table, `group_grew_a_lot`, `briefed_callsigns`.
- Rewritten to the new rules: delta-ladder, first-report, "Probably friendly" and unwatched-engagement tests.
- Full suite: 5332 passed, 4 xfailed. `subproject-checks.sh body-layer --verify` passes.

## Limits

- With OBSERV/sight at home there is no binocular look, so the look ends at the cap.
- Look resolution lags the optics by one poll.
- More danger events (unwatched AD). Bounded by cooldown and hysteresis.
- Unflown: batch flight feedback, with no live check agreed.
