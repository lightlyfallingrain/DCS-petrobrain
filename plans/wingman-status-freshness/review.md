# Wingman status freshness review

Reviewer assessed `97c0ef1320caff3ae189ca8a19e80b31495c49a0`. **APPROVED.**

- Collector age derives from the monotonic receipt time paired with the snapshot in one publication. The additive HTTP field ages a frozen cache and keeps the existing wall-clock field and null behavior for older callers.
- Body-layer checks elapsed time on its own clock, covering request delay and time until use. Manual and automatic status share the same mission, member and freshness gates. An absent age field retains legacy behavior. Invalid explicit values fail closed before arithmetic.
- Independently ran all four unit-velocity API tests and 25 manual and automatic status tests. All passed. These exercise positive and negative wall-clock offsets, cache expiry, recovery, transport delay, invalid ages and the legacy fallback.
- The pilot's sample establishes collector availability during investigation. The observation used for the failed live reply remains unknown.

Next action is performance and security review.
