# AC-B6 — alignment

## Goal check

**Verdict: ALIGNED-WITH-CONDITIONS** (Goal Aligner, 2026-12-21, at `5a4c2f04`).

**Why (player):** Petrovich's speaking/busy state is keyed on an uncalibrated word-count estimate
(`SPEECH_RATE_WPS = 2.5`). He can talk over himself, leave dead air, or hold guidance on a guess.
An urgent interrupt makes the guess wrong in both directions, and nothing can observe that today.

**User decisions (2026-12-21):**

| Question | Decision |
|---|---|
| Scope | Collector signal plus the body-layer consumer. The estimate stays only as a fallback. The AA-B5 1 s gap is out of scope. |
| Delivery | Push the event the moment playback ends, not via the 1 Hz poll. |
| Local playback (`--target local`) | Emits the same "stopped" event. |

**Acceptance criteria:**

- E1: after a routine line finishes, body-layer is free within about 0.2 s (sim time) plus the
  existing 0.75 s gap, with no word estimate.
- E2: queued lines play in order, and busy lasts until the last line finishes.
- E3: on an urgent interrupt, the cut-off line and the discarded queued lines are reported as not
  finished. Busy then follows the urgent line only.
- E4: a line dropped because the gate is closed, the queue overflowed, or `/audio/stop` was called
  releases busy at once and is reported as dropped.
- E5: a lost event cannot hold busy forever. A bounded timeout or the estimate takes over.
- E6: with no signal source connected, behaviour is exactly today's estimate.
- E7: replay stays deterministic.
- E8: the gap constants do not combine.

**Conditions for the design:**

- Map wall-clock events onto sim-time occupancy, and keep replay deterministic.
- Choose the route: direct collector to body-layer, or relayed via audio-adapter.
- Busy covers the time from push to the start of playback (TTS synthesis and the network hop).
- Reuse the existing `correlation_id`. No second id scheme.

**Defaulted, not asked:** interrupted and dropped lines are reported apart from clean
completions, because E3 and E4 need it.
