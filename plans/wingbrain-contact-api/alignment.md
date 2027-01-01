# Wingbrain contact queries

## Goal check

Goal Aligner reviewed `3b543adfcf763e8f78b98dec29bc114efc3731d6`. Verdict **ALIGNED** for design.


### Expectations

- **E1** User request and WB-10. A rule can read each Wingbrain’s selection and its group independently. Two wingmen may use the same local ID for different units. Reading or modifying returned data must leave belief and selections intact.
- **E2** User confirmed. Nearby groups are within 5 km of the queried wingman. A single resolved unit forms a group of one. Return only individually resolved units and omit count estimates. A rule can still inspect the selected group beyond 5 km.
- **E3** User request. Each unit carries its local belief ID, believed location and altitude. Provide IFF, class, type and the destruction boolean as known. Unknown destruction must be distinguishable from false. A unit can be individually resolved even when its class and type are unknown.

### Evidence and implications

- **E1–E2** `wingbrain/wingbrain.py` holds one selected contact per actor. `belief/percept.py` admits aggregate radio reports. Preserve the distinction between an aggregate selection and a resolved unit. `belief/contacts.py` excludes lost and unresolved identity checks from group reconciliation. Treating every ungrouped record as a singleton risks exposing duplicates or stale contacts. Inferred boundary convention for design review is inclusive horizontal range to any eligible member, returning the whole resolved group.
- **E3** `perception/wingman_source.py` estimates altitude for some optic follow-ups. Ordinary visual observations currently project at observer altitude. Carrying an uncertain estimate consistent with existing visual perception is in scope. Preserve observation and targeting behavior. Avoid passing through exact simulator geometry or presenting observer height as a measurement.
- **E3** The local store can hold IFF. Burning, lost contact and engagement completion give insufficient evidence for a per-unit destruction verdict. The existing contact model lacks a dedicated destruction verdict. Treat this as unknown until explicit evidence exists.

## Plan check

Goal Aligner reviewed `de5fbe18e6790b6acd86f1ec47f4f276e32669d2`. Verdict **ALIGNED** for implementation.

- **E1** Explicit slot reads in crew rules and actor-scoped reads isolate stores. Checking roster identity and mission receipt covers a restart that reuses a sequence. Document the distinction between radio handlers with only a recipient set (`wingbrain/radio.py` around line 409) and per-actor dispatch around line 488. The planned actor-only rule makes data unavailable in the former. Verify this case. An applied selection remains readable when position is unavailable.
- **E2** Selection ID plus optional unit and resolved member array preserves aggregate selections without manufacturing identities. Horizontal radius inclusive of any resolved member and whole-group return are reasonable interpretations. A missing nearby list signals unavailable geometry. An empty list means no nearby resolved units.
- **E3** An independent uncertain visual altitude estimate respects the percept boundary. Verify the estimate reaches a real Lua rule and seeded detection behavior is preserved. Surface report heights are usable. The airborne radio fallback and unsupported destruction verdict remain unknown. Document those limitations.

No pending user decision. Next action is implementation and verification against E1–E3.
