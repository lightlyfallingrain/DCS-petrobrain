# WB-B16 — Read Wingbrain contact belief in Lua rules

- [x] **WB-B16 — Expose each Wingbrain's selected contacts and nearby believed groups to Lua rules.**

The read-only query returns applied selections, their resolved group members, and groups with a resolved member within 5 km horizontally of the queried Wingbrain. A single resolved unit appears as a group of one.

Unit rows carry the local belief ID, believed position and altitude, and available IFF, class, type, and destruction status. The API uses Lua `nil` for unknown values. See the [Lua rule API](../../body-layer/config/rules/API.md#wingmanget_contactswingman).
