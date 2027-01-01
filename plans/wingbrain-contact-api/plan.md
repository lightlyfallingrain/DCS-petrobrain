# Wingbrain contact queries

Architect reviewed `d43df851c84094aeb976a658e8168bf70a4868ca`. Verdict **READY FOR ALIGNMENT RECHECK**. Scope and acceptance follow [alignment](alignment.md).

## Lua contract

Add `wingman.get_contacts([wingman])` to the checked registry. An integer flight slot addresses one Wingbrain. Omission uses the current actor, with no flight-wide default. Wingbrain-trigger code can read its own actor, addressed radio code can read only its current actor within the recipient set, and unscoped crew code can name an active flight slot. Lost-wingman handlers get no data. Reads leave radio addressing, selection and belief untouched.

- A successful read contains `ok = true`, `selected_targets` and `groups`. A missing actor, invalid scope or unavailable mission returns only `ok = true`. Arrays are fresh, dense Lua tables. An active Wingbrain with no selection has an empty selection array.
- Each selection row contains `belief_id`, optional `unit` and `group` (the resolved member array). Current Wingbrain state holds at most one applied selection. A queued command becomes visible after application. A current unresolved aggregate can retain its selection ID and any resolved group members without a unit row. Lost or removed selections yield no row.
- Each group is an array of unit tables. A resolved ungrouped unit produces a one-row group. Include a group when any resolved member is within 5 km horizontally, inclusive, of the queried Wingbrain. Return all resolved members of qualifying groups and of the selected group, including those outside the radius. `groups` is absent if the Wingbrain has no fresh usable position.
- Unit rows contain opaque store-local `belief_id`, `x` and `z` in DCS grid metres, plus `altitude_m` MSL, `iff`, `unit_class`, `unit_type` and boolean `destroyed` where known. Unknown values read as `nil`. IDs are local to the individual actor's store. Lua edits affect only the returned tables.

## Implementation

1. Add optional finite estimated altitude to visual `Observation` and its closed `Percept` projection. At an admitted visual contact, sample altitude with the same cross-range noise model as the existing optic follow-up, using a separate random stream so current scan, bearing, range and follow-up draws retain their sequence. Read the estimate from the contact's latest percept. Use existing reported surface altitude if present. Leave the existing position, association, grouping and engagement paths intact. Airborne radio reports currently carry a flat-model fallback, so supply no altitude from that fallback.
2. Build the projection over one actor's store on the crew poll thread. Match both mission sequence and receipt against the manager's accepted roster, and require a present, living actor. Reuse the current ownship-state freshness check for the range origin. Resolve eligible contacts once, excluding lost records, open identity checks and unresolved aggregates from unit rows. An exact one-unit cardinality qualifies independently of classification specificity. Use current group membership once, followed by remaining singletons, keeping ordering stable by belief ID. Read held or pilot-supplied local IFF and folded classification. Use no simulator identity joins or destruction inferred from burning, missing data or attack completion. Current belief has no explicit per-unit destruction fact, so the field is currently absent.
3. Bind a typed callback through `ActionContext` and the live manager. Use the existing bounded slot validation and recursive Lua conversion of scalar-only data, with no new global, command or transport. Materialize unit rows only for selected or nearby groups. Document the result and availability in the Lua reference.

## Verification

Exercise real Lua dispatch through manager-backed callbacks with two actors sharing local IDs, radio and trigger scopes, same-sequence restart, slot removal, missing position, and table mutation followed by a fresh read. Cover queued versus applied selection, aggregate selection, loss and open identity checks, whole-group inclusion at 5 km, selected groups outside range, singletons, classification levels and unknown metadata. Use seeded visuals to verify estimated altitude and unchanged scan/follow-up draws. Run changed-file and full body-layer checks. Review per-query scaling over retained contacts and repeated reads.

## Decisions Requiring User Input

**Answered.** **U1** Radius origin is the queried Wingbrain. **U2** Only resolved units appear in member arrays, with no count estimate.

Next is Goal Aligner recheck of the contract, then implementation.
