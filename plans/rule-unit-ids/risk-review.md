# Lua flight unit IDs risk review

- Role — Performance & Security
- Reviewed code — `8ed99c298d7aa1e9c5e79e387b2a670a8ee21ba8`
- Overall verdict — **APPROVED**

**Performance approved.** The census and throttled recovery each add one protected lookup per participating aircraft inside the existing bridge call. Body-layer adds one linear roster pass to publish an immutable snapshot. The player reader is constant time. The wingbrain reader allocates a fresh table proportional to active members. Existing network requests, polling cadence and rule instruction budgets still apply.

**Security approved.** The existing roster transport carries optional positive integers validated before conversion and again before publication to Lua. The mission tag and active-AI roster join scope rule access. Lua gets primitives and a fresh native table. The change adds no listener, writable state, runtime-generated scripting source, or route into crew belief, actions or effectors.

Independent checks passed 30 aircraft-layer census, recovery and roster transport tests, the body-layer Lua identity regression and the feature diff check. Cost analysis follows the call paths and allocation bounds. Live DCS timing was outside verification scope.

No action items. Next, independent DoD.
