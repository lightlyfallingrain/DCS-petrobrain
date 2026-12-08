---
name: optimization-activation-untested-behind-correct-fallback
description: A test that only checks the RESULT of an optimized path can pass identically whether the optimization ran or the code silently fell back — mutate the gate itself to tell the difference
metadata:
  type: feedback
---

Found reviewing WM-M11 Stage 3 (`store.reader`'s resident-feature cache for `nearest_feature`,
2026-12-07). The plan added `_resident_cache`/`_resident_cache_key`/`_resident_features` plus a
2000-row gate, and three new tests: "agrees with SQL path", "gate falls back above threshold",
"invalidates on rebuilt file". All three go only through the public
`nearest_feature(..., use_resident_cache=True)` surface and assert the *returned value* is
correct.

**Why this is a gap, not a pass:** `nearest_feature` has a correct, independently-tested fallback
path (the expanding-radius SQL search) for when the cache gate declines. I mutated the gate so it
*always* declines (`count_features(...) > -1`, i.e. never caches anything, every call silently
takes the fallback) — all three tests still passed. None of them can tell "the cache fired and
returned the right answer" apart from "the cache never fired and the fallback returned the right
answer", because both produce the same correct value. A future refactor that silently breaks the
gate (e.g. an off-by-one, a wrong comparison operator, a key collision that always misses) would
ship with a fully green suite.

**The fix is cheap and was available in-file**: the test file already imports a private
constant (`_RESIDENT_CACHE_MAX_FEATURES`) from `store.reader`, so reaching for `_resident_features`
or inspecting `_resident_cache` directly is consistent with this codebase's own test style, not a
new convention. A test needs to assert the mechanism is *engaged* — e.g. call `_resident_features`
directly and assert non-`None` under the threshold / `None` over it, or monkeypatch
`all_features`/`count_features` and assert it is called once across N repeated `nearest_feature`
calls (proving residency), not N times.

**How to apply:** whenever a plan adds a cache/fast-path/gate whose entire job is "skip the slow
path", don't stop at "agrees with the slow path" and "falls back correctly above threshold" —
those are both reachable, and both green, with the fast path permanently disabled. Mutate the gate
condition itself (not just insert enough rows to cross the real threshold) and confirm at least one
test goes red. This is the same class as [[feedback_mutate_the_assertion_not_just_the_accessor]]
and [[feedback_latent_unreachable_is_not_the_same_as_unexposed]], applied to a performance
mechanism rather than a guard/exemption list — the project's "Verify by mutation, per entry, not
per set" standing rule covers sets and guards explicitly; this is the same hazard in a cache gate.
