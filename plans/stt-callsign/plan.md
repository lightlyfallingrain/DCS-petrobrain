# STT callsigns

Architect reviewed `d68d20bc762138c13d67d8918f48f4f161ae5b9b`. Verdict **APPROVED for template support**. Live radio behavior awaits U1.

## Goal and acceptance

A template can declare `<address:callsign>` at the start or after a literal. The slot preserves identity as a string, including leading zeroes, and recognizes a flight index, a two- or three-digit Soviet label, and a named NATO label with separate flight and member digits. “Six two”, “Springfield one two” and “two” produce `62`, `springfield12` and `2` respectively. “Dragonfly one” produces `dragonfly1` with no mission vocabulary. “Colt four one” and “Colt four two” remain distinct.

## Design

- Add a slot in `audio-adapter/src/rule_patterns.py`. Use the same consumer for exact matching and template alignment. Read literal decimal tokens and known digit words, respecting follower literals. Keep an anchored, full template match and reject incomplete or overlong values. Do not repair a callsign by sound. Compact and split STT forms normalize to the same value.
- Use the existing compact reading's `briefing_facts.value.own_callsign` and `friendly_flights[*].callsign` for mission vocabulary. These are display fields. Split comma-joined labels and validate shape before use. They do not establish roster-member mappings. Known NATO flight names can license the name plus flight and member digits for lexical recognition, preserving both digits. Keep the fixed Dragonfly form independent of the briefing. An absent compact reading supplies an empty mission vocabulary. Route-only readings currently have no briefing facts.
- Reuse the versioned `PUT /rules` snapshot for optional immutable briefing vocabulary. Bind it at compilation to callsign slot elements so exact and tolerant matching and collision probes see the same inputs. Keep the built-in sample accepted. Re-push when vocabulary changes and use the existing retry after adapter restart. Reset mission vocabulary on mission change, and apply facts only from the accepted current reading. Include relevant name words in prompt construction on channels with callsign templates and check overflow through the existing prompt budget path.
- Document accepted forms and the canonical string in the rules reference. A template slot carries a heard identifier. Keep interpretation and action with the body layer.

## Verification

Test split and compact transcripts, leading zeroes, case, and a command with its own numeric slot. Test distinct member strings, unbriefed NATO names, invalid or partial prefixes, and Dragonfly with empty vocabulary. Register a callsign template through the normal server path and exercise a transcript match with fixture briefing labels. Verify the same installed rule stops accepting an obsolete name when the mission changes. Preserve existing bare, flight-index and frequency-gated RA-2 behavior. Run touched subproject checks and full suites.

## Decisions Requiring User Input

- **U1 Pending.** Whether “Dragonfly one” is solely a recognized template value or addresses the whole flight in existing radio commands, with “Dragonfly one two” addressing member two. That choice controls changes to `match_radio_transcript` and dispatch. If live addressing is requested, first establish an authoritative callsign-to-active-roster join for mission labels, including an explicit ambiguity rule for compact numeric labels that overlap legacy indices 10–16. Briefing display labels alone cannot supply that join.

Next action is implementation of template support. Reassess the live design after U1.
