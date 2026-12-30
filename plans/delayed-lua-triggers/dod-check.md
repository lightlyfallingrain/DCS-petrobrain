# Delayed Lua triggers

Light-workflow DoD at `d0f6bda0646351166efedb3f11bf7674d2545b2b` — **FAILED**.

- A real Lua handler successfully scheduled 33 same-deadline firings of a trigger with one listener. The deadline tick delivered 32 and reported a work-limit error. The next tick delivered zero. The tick removes every due event before processing and discards accepted firings that exceed the tick budget.
- Focused sandbox, radio and body poll tests passed (139 tests). Body-layer formatting, lint, types and test collection passed. The wider fast-test run was still in progress at verdict time. Offline verification only.
- BL-B95 and the Lua API cover the requested behavior. Keep the queue and per-tick work bounded while retaining accepted events until dispatch. Add a regression for co-due events and repeat independent verification at the fixed revision.
