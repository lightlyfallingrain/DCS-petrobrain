# Retiring superseded Lua actions

## Goal check

Goal Aligner reviewed `ff27230a9ed7f1d9e5ef1864f9ea5a1a45ba635b`. **ALIGNED** for design.

**U2.** The user authorized removing command-specific Lua calls and their obsolete Python code once general actions replace them. The scan batch owns directional scans. This batch covers the other December 30–31 migrations. Rule authors should be able to compose commands from checked actions while pilots retain the behavior of the shipped commands.

### Expectations and evidence

- **E1.** Retire the four compatibility actions documented in the Lua API, `mark.from_mark`, `mark.from_waypoint`, `mark.fly_to` and `waypoint.fly_to`. The shipped rules already translate and add an offset or fly toward a retrieved coordinate. Preserve offset provenance, precision, ground-height requests, waypoint zero, missing-reference refusals, controls checks and named arrivals. Inspect `tools.mark_exists` and `mark.exists` for redundancy. The current existence query accepts an entry without a position while `mark.get` requires one.
- **E2.** Retire `wingman.set_radio_channel` and the obsolete transmission-time retune path. Keep the shipped Lua choice of default, successful playback before each sender's lookup and tuning, and the agreed missing-data response on the old frequency. Document how custom rules migrate.
- **E3.** Retire superseded formation behavior wherever per-receiver layouts and offsets cover it. Preserve Mode 1's explicit Flight call, partial reception and Four following Three. The native radio request still handles Modes 0 and 2, including immediate transport refusal. Queued shared presets, arbitrary leads and vertical offsets also have capabilities the Mode 1 radio setter cannot express. Keep those capabilities available.
- **E4.** Check remaining recent migrations for obsolete adapters. Ownship at PTT release, contact belief, short snail references, mark transmission and per-wingman circle orders all carry distinct semantics. The cockpit migration already removed its previous sequence machinery.

Preservation of distinct capabilities and concise migration guidance are inferred from the user's replacement criterion. No outstanding user decision. Next action is architecture with an explicit caller audit and verification of the retained behaviors.

## Plan check

Goal Aligner reviewed the [design](plan.md) at `df5dd9e276d0319007fc80b6e3dad47177f6863a`. **ALIGNED** for implementation after scan integration.

- **E1, E4.** Coordinate callers have migrated. The design retires the indexed wrappers and unused helper, keeps the position-independent existence query and preserves arrival labels, provenance and distinct mark operations.
- **E2.** Custom radio calls move to the same successful playback completion gate as shipped rules. Transmission accounting and reply order still serve active exchanges.
- **E3.** Default preset delivery stays queued. Immediate delivery retains live radio scope, whole-flight admission and transport refusal for native formation. Mode 1 still assigns only actual Flight recipients, with Four following Three.

U2 is covered. No open decision. Next action is implementation and verification against the scan-integrated baseline.
