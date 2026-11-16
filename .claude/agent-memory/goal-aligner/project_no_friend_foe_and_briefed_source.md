---
name: no-friend-foe-and-briefed-source
description: User 2026-11-16 - IFF not built, Petrovich cannot tell friend from enemy; "briefed units" must not be assumed to be MI's expected_threats (positionless, partly hidden-unit-derived)
metadata:
  type: project
---

**User-confirmed world fact, 2026-11-16 (BR-2 Stage 5 goal check):** *"IFF is not build yet, we
don't yet know the difference between friendly and enemy unit. Will later."* Any expectation about
friendlies, or about calling a seen unit friend or foe, depends on `[[BL-B12]]` and is not current
scope. Meanwhile a seen unit is spoken by type only, and a side word appears only when a source
(the briefing) gives it.

**Why:** the pilot's own example answers include "friendly units near village". Read literally, that
invites a planner to build friend/foe into free text, when no data supports it.

**How to apply:**
- When a goal names friendlies or enemies, check whether the expectation needs IFF. If it does, mark
  it as future work and state what is safe to do meanwhile.
- When a goal names "briefed" or "expected" units, check whether a usable source exists: one that
  has a position and is filtered of author-only knowledge. As of 2026-11-16, MI's `expected_threats`
  failed both tests. They never reached body-layer, carried no position, and were partly derived
  from hidden/late-activation groups. Re-check the code; it may have changed.

See `plans/brain-tool-calls/alignment.md`, goal check 2026-11-16, Q1–Q2.
