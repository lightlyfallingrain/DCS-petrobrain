# AC-B25 — Export attributed DCS firing events

- [x] **AC-B25 — Export attributed DCS firing events**

Export gun bursts and launches when either the initiator or intended target is within the horizontal player bubble. Group records by DCS initiator ID. Capture both endpoints' IDs, positions and classes when available, plus the DCS weapon name, mission start and end times, and correlated hit evidence.

Retain completed records until body-layer acknowledges a read. Body-layer's use of the feed is tracked separately in [BL-B185](../../body-layer/ROADMAP/BL-B185.md).
