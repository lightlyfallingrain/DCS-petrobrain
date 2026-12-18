# BL-B172 — performance review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units.

### Performance Review
Batch: Stages 1-6 + review fix e7e77dbf · f0b83cea..e7e77dbf (mitigation commit following this
report, staged in the worktree at review time)

Frequency classification: matcher branches run once per spoken utterance (human rate);
`drain_boresight_target` runs per body poll but only while a scan-first intent is armed
(<=15 s window, explicit command only); `_active_gaze` box construction runs per poll only
while a boresight scan task stands. Harness can-fail probes asserted before timing
(`_boresight_word_heard` true/false cases; sleep-free direct calls).

Measured (audio-adapter, 2000-call loops): `_boresight_word_heard` typical transcript
17.6 us/call pre-mitigation; hostile 5000-char word 456 us/call pre-mitigation;
post length-guard both ~7 us/call. The guard is exact-preserving (lengths outside
6..15 cannot reach ratio 0.75 vs the 9-char target).

### Findings

#### Drain re-runs the full enrichment-backed choice every poll while armed
- **Location:** `CrewConsole.drain_boresight_target` -> `_choose_attack_target` -> `_report_scope`/`get_contacts`
- **Risk:** per poll for up to 15 s, a full describe of every contact (sqlite-backed enrichment) even while the box is empty -- the common case for most of the window.
- **Action:** NOW (applied in-batch)
- **Mitigation:** cheap believed-contact pre-check (`contact_in_boresight_box` over `store.contacts`) before the full choice; subset argument makes outcomes identical. Blank-box drains are now O(contacts) trig-free checks. Pinned by the extended scan-first test (blank drain no-op, intent stays armed).

#### Matcher difflib scan over transcript words
- **Location:** `audio-adapter` `_boresight_word_heard`, called on transcripts reaching the engage branch
- **Risk:** superlinear difflib cost on absurdly long words from a hostile/broken STT transcript (measured 456 us at 5000 chars -- bounded in practice by whisper output, utterance-rate only).
- **Action:** NOW (applied in-batch)
- **Mitigation:** exact-preserving 6..15 length guard; measured ~7 us/call worst case after.

#### Standing boresight scan sweeps
- **Location:** `body._active_gaze` SearchBox (near 0 .. player bubble) consumed by existing `_search_sweep` / `_sight_in_regard_sweep`
- **Risk:** wider range band than a commanded sector's `_SEARCH_BAND_M`; step count grows modestly with band count, and steep close-range binocular bands are swept outside the elevation box (pre-existing `scan_point` posture).
- **Action:** MONITOR
- **Mitigation:** none now; coverage pinned by test_body's boresight sweep test (azimuth bound + elevation-band reach + sight regard). Revisit only if sortie logs show glass-budget pressure during boresight scans.

### Verdict
APPROVED — MONITOR
