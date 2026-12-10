# MI brief page — editing the Navigation plan: explore notes

Branch `feature/mi-brief-nav-edit`. DCS World video game add-on (Mi-24P), single-player.

## Request (user, 2026-12-10, verbatim)

> *"next task, mission interpreter player facing briefing page - editing flight plan
> - add row
> - delete row
> - edit row
>
> First stage, changes only affect html view.
> Later stage, changes are relayed to Petrovich (by a button press on briefing page)."*

## Already on file

`plans/mi-brief-prose/explore-notes.md` (2026-12-08): *"Later stage will be user editing the data
and those edits coming back to Petrobrain as knowledge that can be used ... edit navigation plan:
add, edit, delete waypoints. -> automatic recalculation of nav data."* MI-8 kept that possible:
page built from data, nav numbers computed from waypoints, an edited value distinct from what was
read from the file. ETA column: *"keep it. It can be usefull especially when player editing is
built."* (The current page table has WP / Place / Crs °T / Dist km / MGRS — no ETA column.)

## Edit-mode UI (user, 2026-12-10, verbatim)

> *"- let's have an edit mode for the navigation plan. right top corner, button edit/done.
> - in edit mode
>   - place and MGRS fields can be edited
>   - at right edge of row, trash can button that deletes row
>   - at left edge edge, on the row separation line, '+' button that inserts row at thet location.
> - wp number is automatic and stays in order"*

## Answers (user, 2026-12-10, verbatim)

Asked: course/distance recompute (with the note that browser-side MGRS math can differ by a few
degrees from DCS's planar grid, recommending a lookup-only call to the MI service); Place after an
MGRS edit; WP0 and '+' at the ends; persistence across reload; what Petrovich does in stage 2.

> *"1 - data insertion:
>     - user adds WP position by MGRS. Course and distance computed and updated automatically.
>
> 2 - stay what user typed. if black, look up.
> 3 - no, that would require changing the .miz file. out of scope. No '+' above eihter. DCS sets
>     the initial location, we cannot change it.
> 4 - browser page refresh - yes. New run of MI - no.
> 5 - update his knowledge of the waypoints and acknowledge he has them. Fire a trigger so that a
>     custom rule can be written for possible actions."*

Read as:

- **Position is entered as MGRS only.** Course and distance recompute automatically. The
  recommendation to convert through the MI service (lookup only, nothing stored) drew no objection.
- **Place**: what the user typed stays; blank → looked up from the world model ("if black" =
  "if blank").
- **WP0 is fixed**: not editable, not deletable, no '+' above it — DCS sets the start; changing it
  would mean editing the `.miz`, out of scope. ("No '+' above either" — read as: no '+' above WP0;
  a '+' on the line after the last row is not ruled out — confirm at plan review.)
- **Persistence**: an edit survives a browser page refresh; a new MI run of the mission starts again
  from the mission's own plan.
- **Stage 2**: the Send button updates Petrovich's knowledge of the waypoints, he acknowledges he
  has them, and an event fires so a custom rule can be written for further actions.
  **Dependency, noted by the main loop:** user-written rules are `[[BL-17]]` (parked 2026-11-18) /
  `[[BL-B95]]` (deferred). Stage 2 can fire a named event now; writing a rule against it waits for
  that mechanism.
