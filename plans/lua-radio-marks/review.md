# Lua radio review

Reviewer assessed `e697791320ecf81ecf846685cfcbe5ac9ca37332` at handoff `99b361f544819bb541ec0580c7bd7dfebe89fe3e`. **NEEDS REVISION.**

## Required findings

1. **E5 / U3.** `body-layer/src/rules/actions.py:2077` applies the radio-only mutation guard to the pure queries `wingman.get_formation`, `wingman.get_position` and `wingman.get_lead`. With the production context, each returns `NO_RADIO_CALL` outside reception. The same guard rejects an autonomous wingman's own explicitly addressed `set_position` and `set_lead` actions. Preserve query access and valid self-scoped mutation. Require received authority for changes to another actor or the flight.
2. **E6 / U3.** `body-layer/src/wingbrain/radio_worker.py:346` proceeds with peer transmission after failed roster synchronization. Its transmit call also omits the expected source frequency. A real loopback repro registered 2 and 3 at 125 MHz, retuned 2 to 126 MHz, and let the next membership requests fail while transmit remained available. The service emitted 2's course order on stale 125 MHz and Body admitted it for 3 after roster recovery. Gate sends on successful synchronization and check the peer's current source frequency at transmission. Test the failed membership update through the service.

## Reverified

The initial findings are resolved. Snail conversion uses the stored fractional coordinate. Bootstrap requires a Mi-24 profile, and matching startup offers now include the mission receipt as well as sequence. The revised path admits debug and Lua orders through radio reception and separates accepted readbacks from optional player audio. Direct wingman action scope is thread-local and the native Cover Me path checks the addressed flight.

Independent changed-file verification passed for aircraft-layer (1,412), radio (nine), and body-layer (4,031 passes, one skip, four expected failures). Changed Export Lua parsed under Lua 5.1 and the command map was current. No live DCS check ran.

Next action is implementation fixes and independent re-review.
