## Goal check

Goal Aligner · c9b651d720748e6a65bb5006531fb12f3e8b0965 · **ALIGNED**

The player should be able to send a coherent second element away and compare Wingbrain formation flight with native DCS before choosing a controller.

### Expectations

1. **E1** Start with a player-led four-ship. When Three receives a steering order, Three leads away and Four tracks its assigned position relative to Three, including through a course change. Two keeps its task.
2. **E2** In the assembled flight, Two and Three follow One. Three leaves room for Two and Four follows Three. A detached demonstration alone covers only E1.
3. **E3** Support WB-B3 formations for their respective aircraft categories. Tight, normal and spread produce successively larger distances while preserving the formation shape. Research missing geometry and identify estimates.
4. **E4** Keep both controllers available for comparison. Test each through its actual command path before deciding which to use. Distinguish offline results from observed DCS flight.

### Evidence and implications

WB-B9 and body-layer/src/wingbrain/manager.py currently give both aircraft the same resolved goal. Equal headings and speeds can preserve a misplaced offset. Exercise E1 with Four displaced, then vary Three’s actual movement and check whether Four corrects toward its moving slot. WB-B9 steering is available now. Its attack coordination work can proceed independently.

WB-B3 requests a group option and preserves individual assignments. Its group response in DCS remains unverified. Inferred continuity expectations for E1–E4 include retaining the native default for comparison, respecting superseding assignments and ending detached control on rejoin or roster loss. Preserve bounded crew knowledge. WB-B12 owns visual acquisition and new rejoin behavior.

No blocking user decision. Next, the architect should specify controller selection, slot evidence and comparison criteria. Defer any permanent controller choice until comparison evidence is available.
