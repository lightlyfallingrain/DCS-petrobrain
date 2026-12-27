# RA-2 — Radio procedure design

Architect reviewed `2c9b699c0c05b9e0097fbdd8632119ec33569fdf`. Verdict **READY** for addressing, reply scheduling and channel changes for authored Mi-24P presets.

## Goal and scope

Deliver E1–E4 in `alignment.md`. Preserve the existing meaning of unaddressed wingman commands and the configured starting frequency. The current supported cockpit is the Mi-24P. Belief transfers belong to WB-12.

## Addressing and check-in

- At the audio-adapter's radio-only matcher, recognize a leading “flight” or a supported spoken/digit flight number, then match the remaining words with the existing rule registry. Preserve full consumption, ambiguity handling and recognition fallback. A bare “flight” becomes a dedicated check-in token. Route an explicitly addressed malformed command as a miss, so it cannot fall back to a broadcast command. Extend radio prompt bias with the address/check-in vocabulary and verify its budget.
- Carry an optional validated addressee with the command through the existing transcript and radio path. The radio service continues to resolve tuned recipients by frequency. Body-layer intersects those recipients with the explicit addressee and current roster before running the existing rule; an empty selection makes no action or reply. The original utterance stays available for logging. A bare check-in uses the same recipients but takes no flight action and always produces number-only speech.
- Keep flight number order independent of the order in which the current rule reports accepted recipients. Rule acceptance and reply readiness are separate. A missing, departed or off-frequency member cannot produce a late reply to a call they missed.

## Reply scheduling

- Keep one current player exchange in body-layer, identified by mission and received transmission sequence. Snapshot the expected numbers and tuned recipients at receipt, using the local roster for expected flight positions. Capture the rule's accepted recipients/readback text once, so the scheduling loop never repeats flight actions. Use current member identity and authoritative readiness to decide when those accepted recipients may speak. Existing in-flight or queued speech can make a member temporarily busy. Do not invent random silence or delay.
- Walk expected numbers in order. A ready recipient speaks on their turn. Silence advances after the bounded reply timeout. Recheck temporarily busy recipients once at the tail after the scheduled turns and append ready members in number order. The first actual reply of a command uses the full readback; subsequent replies say only the number. If all scheduled turns were silent and a late member is first to respond, that member gives the full readback. A tail reply after an existing full readback is number-only.
- Own reply transitions on the crew poll, with an injectable monotonic clock, one outstanding reply, no sleeps and bounded exchange lifetime. Reuse `WingmanSpeech` and its PTT gate. Give scheduled replies correlation IDs and forward them through radio to the existing playback-ended event route. Use completion to start the configurable inter-reply gap (default 2 s). The audio HTTP success is an enqueue acknowledgment on the collector path. Bound missing completion with a timeout and distinguish transmission failure from a successfully transmitted line the player could not hear. A newer received radio call or mission change discards pending older replies; verify identity immediately before worker delivery. Let any committed in-flight line settle before releasing the next exchange's reply.

## Channel change

- Resolve the spoken cockpit radio and preset to mission-scoped integer Hz before initiating any switch. Reuse `mission-interpreter/src/miz/radio_presets.py` for names and zero-based numbering, and `runtime/route_read.py` for the deterministic ownship selection. Add optional normalized presets to the existing keyed, model-free route result; ingest through `MissionInterpreterClient` with its existing key and stale-result checks. The full reading is insufficient because hot/air starts never request it. Current cockpit telemetry reports effective tuning, and inactive live/default presets have no verified source. When the current mission or configured services lack a preset mapping, no member moves or confirms that destination. Document this limit and keep normal addressed radio calls available.
- Use the same addressed exchange for acknowledgement. Snapshot each acknowledging member's old frequency; transmit with that origin and verify the member is still on it. Commit the member's new frequency only after the old-frequency acknowledgement has been sent. A member who misses the order or cannot transmit keeps its frequency. No automatic check-in. Bind queued tune work to mission, member and command identity. Keep per-member desired frequencies with body-layer's radio lifecycle and have its existing radio worker serialize roster updates and publish registration changes so the next command uses the new frequency. Start new members at the configured initial frequency. Re-register current desired frequencies on service reconnect.

## Stages and verification

1. Addressing and check-in. Check numeric, spoken, flight and unaddressed calls, malformed and ambiguous prefixes, prompt budget, and named/tuned/active recipient intersection through loopback. Keep the existing wingman rules and regression suite.
2. Scheduling. With a deterministic clock and playback events, prove 2's full reply followed by 3 and 4, missing 2 followed by 3's full reply, and late 2 after 4. Cover disabled radio, PTT held, destroyed/replaced members, playback interruption and timeout, new command supersession and mission reset. Verify generated bounded tuning defaults.
3. Preset and tune. Verify the Investigator's mapping against fixtures, including radio names, channel zero, duplicate frequencies across presets, missing data and mission restart. Through loopback record the old-Hz acknowledgement and subsequent new-Hz registration. Call “Flight” from each frequency and verify only tuned recipients answer. Cover invalid destination, acknowledgement failure and registration retry.
4. Run full checks for touched subprojects, verify generated rules and command map, then get independent correctness, performance/security and DoD verdicts at the tested revision.

## Decisions Requiring User Input

- **U1 Answered.** A ready late 2 gives the number only after the scheduled replies when 3 already read back.
- **U2 Answered.** Acknowledge on the old channel, then switch. No automatic destination check-in.

No new user decision is required for the authored-preset scope. If default or live-edited presets are required, escalate the source and user-visible fallback before expanding scope. Next action is the addressing and check-in batch.
