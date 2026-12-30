## Goal check

Goal Aligner · 806fad5239e87bb9fe5fb83df32a04523a7cd0fa · ALIGNED for design

Capture nearby firing in the single-player DCS World video game for later use. The player should experience existing crew behaviour while body-layer reads this feed.

1. **E1** Export gun bursts and individual launches for all sides and unit types when either endpoint is inside the player bubble. The current request supersedes AC-B25’s coalition and infantry exclusions.
2. **E2** Group by DCS initiator ID while preserving distinct, overlapping shots. Retain the firing-time horizontal positions, intended target ID when known, DCS weapon description, mission start and end times, and hit evidence. Pending bursts have a null end time.
3. **E3** Preserve pending and unread completed observations across polls. An early read must still allow delivery of a later hit or end. Failed reads and unrelated readers cannot consume the final update.
4. **E4** Read in the running body layer. Keep new raw observations out of crew belief, actions and speech. Preserve existing emitter, LOS, own-weapon and clock behaviour. BL-B185 remains future work.

### Evidence and inferred expectations

- E1–E2. The LOS Hook uses an inclusive 10 km horizontal radius on DCS x/z. Interpret requested x/y as that map plane. Assess eligibility at firing time and retain it through closure. The September 24 firing research records 45 starts, 45 ends and 37 hits. The observed ground gun’s ends lacked targets. Preserve missing data and avoid substituting the eventual victim for the intended target. Sibling 4958aa9ac carries names only.
- E2–E3. The probe establishes hits. It leaves explicit misses and exact attribution across simultaneous launches unresolved. A missing hit cannot establish a confirmed miss. Recommended boolean meaning is “a correlated hit has been observed”. Preserve uncertainty when correlation fails. Mission resets must isolate records.

### Next action

Architect and Investigator should verify outcome evidence, choose completion rules for single launches, delayed hits and lost ends, and document bounded retention. Escalate if a confirmed miss is required where DCS supplies insufficient evidence.
