# WB-14 performance and security review

- **Role** Performance & Security
- **Revision** Runtime 64f49a5c, reviewed at 919335cf against ec16b6fe.
- **Verdict** APPROVED. Performance approved. Security approved.

The automatic report reuses the 1 Hz telemetry snapshot and existing speech worker, with one queued automatic report and a paced retry. The optional ammo grouping companion is limited to 8192 bytes and is dropped before the existing status payload if the UDP datagram would exceed 65507 bytes. The collector independently validates the rows, mission sequence and count totals. The controller caps receipt history per member and deferred acknowledgements per report at 128 each. A synthetic workload of 16 members with 64 ammo keys each averaged 123 microseconds per observation. A deliberately ineligible acknowledgement scanning 128 receipts for each of 16 members averaged 100 microseconds. Both are local Python measurements of 1000 iterations, excluding I/O and Lua.

The diff adds no listener, execution interface, credentials or dependencies. It preserves the player-origin radio filter and exact acknowledgement matching. Radio frequency, epoch, sequence and wingman episode identity constrain acknowledgement. Worker claims check the report still belongs to the current member and episode. Speech releases its lock before invoking the controller callbacks, and the controller releases its lock before enqueueing work. HTTP runs on the existing worker. New controller tests passed (11), including receive/send ordering, frequency and replacement. Diff whitespace check passed.

Live bridge cost, descriptor granularity and audible delivery timing remain unmeasured.

**Next action** DoD verification.
