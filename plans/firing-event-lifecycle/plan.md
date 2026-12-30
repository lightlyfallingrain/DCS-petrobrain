# Nearby firing records

Architect · 3fb2af96 · Ready for implementation

Deliver the outcomes in [alignment.md](alignment.md) for the single-player DCS World video game. Add initiator and target classes to E2. AC-B25 uses the player bubble for every side and unit type. BL-B185 remains future work.

## Hook and wire

- Capture starts from `S_EVENT_SHOOTING_START` and `S_EVENT_SHOT`. Snapshot numeric DCS IDs and horizontal coordinates at firing time (`x` and `z` in Lua, `x` and `y` on the record). Use `event.target` or the shot weapon's guarded `getTarget()`. Preserve missing target, position and weapon values. Read the DCS weapon name from the available event string or guarded weapon type call.
- Admit a start when either endpoint falls within the inclusive 10 km horizontal player bubble used by the LOS Hook. An unavailable endpoint supplies no membership evidence. Correlated updates follow admitted records even if the endpoints subsequently leave the bubble.
- Use guarded DCS descriptors for broad classes. Prefer aircraft, ship and infantry categories or attributes first, followed by AAA, SAM and armor attributes and a broad ground fallback. Use null when classification cannot be established. DCS attributes apply at event time and avoid coupling the collector to body-layer's type-name heuristics. See [DCS attributes](https://wiki.hoggit.us/view/DCS_enum_attributes).
- Give each admitted start a mission-local sequence. Include the sequence in subsequent updates. Track the active burst by initiator and the launched weapon by guarded instance identity. End bursts on shooting-end or initiator death and launches when the weapon disappears. Record hit evidence by instance when available. For guns, use a unique compatible burst from the same initiator and documented target if available. Preserve ambiguity. The intended target stays as observed at firing time.
- Keep existing emitter, own-weapon, LOS and mission-clock paths. Add a validated, bounded-size subfeed on the existing loopback receiver. Bound fields and split datagrams at record boundaries when needed rather than silently truncating a busy poll.

## Collector and body layer

1. Store records by unique sequence and return lists grouped by initiator ID. A pending observation has null end time. `hit=true` means a correlated DCS hit. `hit=false` means none has been observed, including at completion, because DCS exposes no generic miss event in the reviewed documentation. See [shot](https://wiki.hoggit.us/view/DCS_event_shot) and [hit](https://wiki.hoggit.us/view/DCS_event_hit).
2. Keep the end time separate from final eligibility. Allow a short mission-time outcome grace after end so a hit after a burst end or weapon disappearance can still attach. Use 10 seconds for the initial window as an explicit engineering default. Keep timed-out outcomes distinguishable from observed hits. When a burst end is lost, the next start for the same initiator can close the prior burst as an inferred boundary. Clear outstanding records on mission reset.
3. Add a separate, bounded snapshot read or extend the existing firing read with a bounded page. Return terminal records with collector-issued acknowledgement tokens unique across mission resets and collector restarts. Only final records are eligible for acknowledgement. Use a validated, idempotent POST and lock snapshot/ack/ingest state. Retry a read or acknowledgement safely. Retain active and unread final records within the mission. Page final records in FIFO order to avoid starvation.
4. Read through the running body-layer poll alongside the existing unconditional firing read. Acknowledge only records successfully received and parsed by that poll. Keep these records outside perception, dialogue, belief and effectors. Existing clients can ignore the added contract.

## Verification

Check same-initiator simultaneous shots, both bubble endpoints and an outside pair, missing data, classes across AAA/SAM/armor/aircraft, hit after end, idempotent acknowledgement, lost response, mission reset and existing consumers. Run each affected subproject's checks, validate embedded Lua chunks with Lua 5.1 and exercise the body/collector loopback path. Live DCS behaviour remains unverified unless separately requested.

## Decisions Requiring User Input

Answered. The user set the bubble and no-op body consumer scope, then added both class fields. The outcome encoding and grace are reversible engineering defaults. A confirmed miss cannot be inferred from silence.
