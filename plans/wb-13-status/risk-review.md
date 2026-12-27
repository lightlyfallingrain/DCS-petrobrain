# WB-13 performance and security review

- **Role** Performance & Security
- **Revision** `a2f78758`, reviewed at `bccb8b1b` against `abf2e6aa`. Lexicon delta `bc409f38` verified at `267ed1f2`.
- **Verdict** APPROVED. Performance approved. Security approved.

The existing 1 Hz bridge samples only bounded roster members and reuses the telemetry poll, UDP receiver and HTTP read. The collector independently validates the optional companion, capped at 8192 bytes and 16 records. An oversized encoded datagram falls back to the existing velocity envelope. A synthetic 7757-byte companion with 16 wingmen and 18 weapon entries each decoded in approximately 129 microseconds per snapshot over 5000 iterations on the review host. The body uses its existing poll snapshot and asynchronous radio queue. Full loadouts may take longer to speak and use the existing exchange deadlines.

The loopback UDP listener and existing HTTP interfaces retain their exposure. The scripting bridge uses fixed telemetry code and an internally generated numeric mission sequence for census. Unit and weapon names are framed as data, and validated weapon labels reach the existing JSON speech path. The status command reads only the addressed members, gates the snapshot on mission and age, and sends no simulator control input. The reviewed diff contains no dependency or credential changes.

Targeted aircraft bridge/API tests passed (6), and body status/reply tests passed (4). Diff whitespace check passed. Old, malformed and partial telemetry use the tested unavailable or legacy fallbacks. Live DCS bridge timing, aircraft observations and speech duration remain unmeasured.

The lexicon delta adds one static pronunciation entry for `status` using the existing parser. It introduces no new I/O, execution path or limits. All 31 phonetics tests and the diff whitespace check passed.

**Next action** DoD verification.
