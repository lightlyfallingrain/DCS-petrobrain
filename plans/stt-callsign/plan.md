# STT callsigns

Architect reviewed `040cfae6b65aebcb28877b4a29016e7d0fc1657c`. Verdict **APPROVED** for the confirmed Dragonfly radio addressing.

## Goal and acceptance

A template can declare `<address:callsign>` at the start or after a literal. The slot preserves identity as a string, including leading zeroes, and recognizes a flight index, a two- or three-digit Soviet label, and a named NATO label with separate flight and member digits. “Six two”, “Springfield one two” and “two” produce `62`, `springfield12` and `2` respectively. “Dragonfly one” produces `dragonfly1` with no mission vocabulary. “Colt four one” and “Colt four two” remain distinct.

## Design

- Add a slot in `audio-adapter/src/rule_patterns.py`. Use the same consumer for exact matching and template alignment. Read literal decimal tokens and known digit words, respecting follower literals. Keep an anchored, full template match and reject incomplete or overlong values. Do not repair a callsign by sound. Compact and split STT forms normalize to the same value.
- Use the existing compact reading's `briefing_facts.value.own_callsign` and `friendly_flights[*].callsign` for mission vocabulary. These are display fields. Split comma-joined labels and validate shape before use. They do not establish roster-member mappings. Known NATO flight names can license the name plus flight and member digits for lexical recognition, preserving both digits. Keep the fixed Dragonfly form independent of the briefing. An absent compact reading supplies an empty mission vocabulary. Route-only readings currently have no briefing facts.
- Reuse the versioned `PUT /rules` snapshot for optional immutable briefing vocabulary. Bind it at compilation to callsign slot elements so exact and tolerant matching and collision probes see the same inputs. Keep the built-in sample accepted. Re-push when vocabulary changes and use the existing retry after adapter restart. Reset mission vocabulary on mission change, and apply facts only from the accepted current reading. Include relevant name words in prompt construction on channels with callsign templates and check overflow through the existing prompt budget path.
- Document accepted forms and the canonical string in the rules reference. A template slot carries a heard identifier. Keep interpretation and action with the body layer.

## Dragonfly radio addressing

At the existing radio address boundary in `match_radio_transcript`, recognize the reserved Dragonfly prefix before matching the command tail. Reuse the fixed callsign consumer and canonical forms. Map `dragonfly1` to the existing `"flight"` addressee and `dragonfly1N` to the existing positive integer index. The current body-layer roster and tuned-frequency gates select the eligible recipients. Keep the existing radio wire, channel validation, and response path.

Require an unsigned, well-formed raw prefix as well as a normalized match. The general normalizer removes signs and punctuation, so validate the address span before it can feed routing. Accept compact and split forms, plus punctuation separating an intact address from its command. Reject malformed, partial, excess-digit, wrong-flight, and member-zero Dragonfly prefixes without trying the unaddressed path. Keep the standalone “flight” check-in behavior and require a command with Dragonfly as requested. Briefing labels remain available to template slots and do not resolve active recipients.

## Verification

Test split and compact transcripts, leading zeroes, case, and a command with its own numeric slot. Test distinct member strings, unbriefed NATO names, invalid or partial prefixes, and Dragonfly with empty vocabulary. Register a callsign template through the normal server path and exercise a transcript match with fixture briefing labels. Verify the same installed rule stops accepting an obsolete name when the mission changes. Exercise both Dragonfly forms on the radio entry point and verify that they yield the same addressees as existing flight and numbered commands. Test compact forms, malformed signed or fractional prefixes, zero members, and missing commands. Preserve existing bare, flight-index and frequency-gated RA-2 behavior. Run touched subproject checks and full suites.

## Decisions Requiring User Input

**U1** — Dragonfly radio addressing.

**Answered.** “Dragonfly one <command>” addresses the tuned Petrobrain flight. “Dragonfly one two <command>” addresses member two, using the existing member-index rules.

Next action is implementation and independent review of Dragonfly radio addressing.
