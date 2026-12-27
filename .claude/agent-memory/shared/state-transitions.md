---
name: state-transitions
description: Prevent stale or inconsistent state when mode, identity or lifecycle changes.
---

Map co-moving fields and their real writers/readers. For each transition specify what clears, carries or reinitialises; trace all entry, cancellation, re-entry and failure paths. Test transitions with pre-existing nondefault state, not only fresh instances. Inspect indirect re-issue paths.
