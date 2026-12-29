# Wingman status freshness

Architect assessed `2988f599`. **READY FOR IMPLEMENTATION**.

## Goal

Apply the configured freshness limit to the collector observation at the time the crew uses it. Fresh manual and automatic wingman status should work across host clock differences. Frozen or delayed observations must expire, and the next valid observation must recover without a restart.

## Design

1. Aircraft-layer records its monotonic clock immediately after receiving a datagram and passes that time through successful unit-velocity parsing to the cache. Store the snapshot and receipt time as a single record so HTTP sees a matching pair during concurrent updates. Keep the existing snapshot-only `latest()` contract. Existing direct cache publishers can default to monotonic time at push.
2. On `GET /unit_velocity/latest`, serialize the paired record and add `observation_age_s`, measured on the collector from receipt to response construction. Keep existing wire and API fields, including `received_wall_clock_s`. An empty cache still returns null. A frozen snapshot keeps aging across repeated requests.
3. Body-layer captures its own monotonic clock immediately before requesting unit velocity. Pair this start time with the accepted snapshot for status and clear both on the existing snapshot reset paths. When `status_fields` is used, check collector-provided age plus local time since request start against `STATUS_MAX_AGE_S`. This intentionally counts the full round trip conservatively and includes delays between fetching and use. Check nonnegative finite age and elapsed values. Invalid explicit age fails closed. For a legacy response missing the age key, preserve the current wall-clock check with its existing skew limitation.
4. Keep mission sequence and current member identity gates in `status_fields`. Both manual replies and automatic status continue using it. Preserve all formatting and individual missing-field behavior. Other unit-velocity consumers, data matching, and DCS scripts stay outside this repair.

## Verification

- Verify API age increases for the same cached snapshot and resets on the next valid datagram. Invalid datagrams and wall-clock jumps must leave age behavior unchanged. Check paired receipt and snapshot publication and the null response.
- Verify fresh and stale observations under host wall clocks offset in both directions. Cover transport delay, delayed use, repeated frozen reads, paused feed expiration, resumption, invalid explicit age, and the legacy fallback.
- Exercise manual and automatic consumers, including mission and wingman mismatch. Run the relevant aircraft-layer and body-layer verification suites. The rollout needs updated collector and body-layer processes. The pilot log does not establish clock skew as the sole sortie cause.

## Decisions Requiring User Input

**Answered.** Use a conservative elapsed-time bound, the existing age limit and the existing behavior for legacy collectors.

Next action is implementation and independent review.
