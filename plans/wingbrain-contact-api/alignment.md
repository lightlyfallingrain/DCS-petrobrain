# Wingbrain contact queries

## Goal check

Goal Aligner reviewed `3b543adfcf763e8f78b98dec29bc114efc3731d6`. Verdict **ALIGNED** for design.

Lua authors need to reason about each simulated wingman’s own picture without issuing orders or parsing speech.

### Expectations

- **E1** User request and WB-10. A rule can read each Wingbrain’s selection and its group independently. Two wingmen may use the same local ID for different units. Reading or modifying returned data must leave belief and selections intact.
- **E2** User confirmed. Nearby groups are within 5 km of the queried wingman. A single resolved unit forms a group of one. Return only individually resolved units and omit count estimates. A rule can still inspect the selected group beyond 5 km.
- **E3** User request. Each unit carries its local belief ID, believed location and altitude. Provide IFF, class, type and the destruction boolean as known. Unknown destruction must be distinguishable from false. A unit can be individually resolved even when its class and type are unknown.

### Evidence and implications

- **E1–E2** `wingbrain/wingbrain.py` holds one selected contact per actor. `belief/percept.py` admits aggregate radio reports. Preserve the distinction between an aggregate selection and a resolved unit. `belief/contacts.py` excludes lost and unresolved identity checks from group reconciliation. Treating every ungrouped record as a singleton risks exposing duplicates or stale contacts. Inferred boundary convention for design review is inclusive horizontal range to any eligible member, returning the whole resolved group.
- **E3** `perception/wingman_source.py` estimates altitude for some optic follow-ups. Its normal visual observation currently leaves `belief/association_over_time.py` to project at the observer’s altitude. Genuine believed altitude for ordinary visual detections is part of the requested outcome. Carrying an uncertain estimate consistent with existing visual perception is in scope. Preserve observation and targeting behavior. Avoid passing through exact simulator geometry or presenting observer height as a measurement.
- **E3** The local store can hold IFF. Burning, lost contact and engagement completion give insufficient evidence for a per-unit destruction verdict. The existing contact model lacks a dedicated destruction verdict. Treat this as unknown until explicit evidence exists.

No blocking user decision. Next action is architecture, followed by alignment review of altitude provenance, group boundaries and unresolved selections.
