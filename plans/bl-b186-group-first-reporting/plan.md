# BL-B186 — Group-first contact reporting

Workflow: non-agentic (user request 2026-12-30). All verdicts self-review; independent DoD before merge unless the user waives it.
Entry: `body-layer/ROADMAP/BL-B186.md` (cases, wording, user decisions). Branch `feature/bl-b186-group-first-reporting`.

## Goal

New contacts get "Contact(s), <clock>, looking", then a deliberate binocular look on that area, then one whole report. Close AA/SAM threats skip the look and get "Danger" at once. After the report, the group stays silent unless it matters.

## Design

```mermaid
flowchart TD
  E[unreported contact passes observability gate] --> D{non-friendly AD<br/>inside near-envelope?}
  D -- yes --> X["Danger, SAM, 2 o'clock, close"]
  D -- no --> Q{look open?}
  Q -- no --> O[open MappingLook<br/>speak 'Contacts, 2 o'clock, looking']
  Q -- yes, covers it --> H[hold silently]
  Q -- yes, elsewhere --> W[wait for its turn]
  O --> L[optics: glass covered contacts,<br/>scan paused, no sector/budget lockout]
  L --> R{covered contacts all resolved<br/>or cap reached?}
  R -- yes --> S[whole report via one renderer<br/>close look, resume scan]
```

**MappingLook** (new, `belief/mapping_look.py`, pure state plus one "when" function): covered contact ids, anchor clock, opened time, announced flag. Owned by `CalloutScheduler`; one open at a time.

- Covered set: the anchor contact, its group's members, and contacts that join that group while the look is open.
- Held: covered contacts' `CONTACT_DETECTED`/`REACQUIRED` lines and their group's disclosure. Held lines are deferred, not consumed, like `callout_held`.
- Resolved: no covered contact is still worth a binocular look (`optic_policy.is_worth_a_look`, today's look-finished rule), or every covered contact is lost or unobservable, or the cap (U1) elapsed. body.py computes the still-worth-a-look ids each poll and passes them to `tick`.
- Order: nearest unreported contact first; danger preempts any look; others wait silently, then get their own "looking".

**Deliberate look** (`optic_policy.decide`, new `deliberate_look_ids` param): when non-empty and steady with the scan at home, a glass look starts at once on a covered target, ignoring sector completion, sector wedge and glass budget. Back-to-back looks stay on covered targets until none is worth a look. Then the cycle resumes the same sector. Nothing changes while the set is empty. The sight (OBSERV) path and attack-run guidance are untouched.

**Whole report** (`belief.speech`, one renderer used by push and by "report"):

| Case | Line |
| --- | --- |
| Group, not friendly | "Group, 2 o'clock, medium distance, two BMP, one Shilka." |
| Lone contact | "BMP, 2 o'clock, close." |
| Friendly group | "Friendly group, 2 o'clock, close, armor." (suspected: "Probably friendly group, ...") |
| Friendly, briefed | "Friendly group, 2 o'clock, close, that's Dagger." |

- Where-first ordering. Range is a band word from `belief.range_bands`, not kilometres.
- No "Danger" lead inside a group report. A far AD unit is named in the composition.
- Existing moving clause kept. The ", watched" marker is dropped; the enemy IFF word stays (U5).
- Briefed match: friendly verdict with basis `briefed_position`, nearest briefed `FriendlyGround` within `IFF_BRIEFED_POSITION_MATCH_M`, a callsign present, and no member class outside the briefed unit types' classes. Body-layer reads `callsign` and `unit_types` from the briefing artifact it already loads.

**After the report**: the delta ladder ("Now leading", new-class and AD-repeat arrival clauses) is replaced by one rule: silent, except "group grows a lot" (U4) re-speaks the whole report. Threats arriving later go through the danger rule. IFF update and contradiction lines are unchanged.

**Danger** (`ContactStore.tick` seventh block): envelope evaluated for every contact whose believed class has an envelope and whose IFF is not friendly, not only watched ones. Entry at max range + 1 km (U2). Speaks at once through the existing `CONTACT_ENGAGEMENT_CHANGED` exemption. The leaving line ("Safe from") stays watched-only. Wording: "Danger, <unit word>, <clock>, <band>." The unit word is the class word (AAA/SAM) or the type when known.

## Decisions Requiring User Input

**Answered** 2026-12-30 by the user: U1–U5 below.

- **U1** — Look cap. **Answered:** 15 s from "looking", then report what is known.
- **U2** — "Near" engagement range. **Answered:** max range + 1 km.
- **U3** — Friendly broad kind. **Answered:** only "armor", "vehicles", "infantry" ("vehicles" for other identified or mixed kinds; nothing identified: no kind word). A suspected friendly verdict: "Probably friendly group, ...".
- **U4** — "Grows a lot". **Answered:** member count at least doubles since the report and adds 2 or more; re-speaks the whole report. A grown group whose report words the same (friendly: no count) stays silent; friendly groups get less reporting (user, on review finding 4).
- **U5** — Enemy word in reports. **Answered:** keep it: "Enemy group, 2 o'clock, ..."; no verdict: "Group, ..."; lone: "Enemy BMP, 2 o'clock, close".

Autonomous (reversible): one look at a time, nearest first; held lines deferred not consumed; class-or-type word in the danger line; moving clause kept.

## Stages

1. Speech: one where-first report renderer (group, lone, friendly, briefed) for push and pull; briefing callsign and unit types into the IFF context.
2. MappingLook state, the "looking" line, hold, resolution report, post-report silence and grow rule.
3. Optic deliberate look and body.py wiring (covered ids into `decide`, still-worth-a-look ids into `tick`).
4. Danger for every non-friendly AD contact at near-envelope.

Constants go through `tuning.py` with bounds; defaults regenerated. Mechanism and calibration stay in separate commits.

## Verification

- Unit tests per stage: renderer lines per table row; look lifecycle (open, hold, resolve on nothing-left, cap, lost); deliberate look ignores sector/budget and resumes; danger near-envelope for unwatched contacts, friendly excluded.
- Scheduler replay determinism test stays green.
- Full `body-layer` suite and `subproject-checks.sh body-layer --verify` at DoD.
- Live behaviour: batch flight feedback; no specific live check agreed.

## Risks

- Scan coverage drops while looking (accepted by user). The cap bounds it.
- Existing tests pin the delta ladder and current wording. They get rewritten to the new rules, not kept alongside.
- Danger for unwatched AD raises event volume. The existing cooldown applies.
