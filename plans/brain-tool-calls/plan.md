# BR-2 — Brain tool calls: current state

**Replan before implementation.** The previous plan predates the latest sequencing decision.

- Priority: after BL-17 (including BL-B160), per X-T33. Use Lua rule IDs, not the old command tokens.
- Goal: useful free-text and complex questions or requests; retain the asynchronous body/brain boundary, validated tool schemas and code-owned truth.
- Stages 0–3 delivered; later stages need scope review. User prioritised Stage 5 free-text over the previous order. Existing `feature/br2-free-text` alignment has unresolved questions; verify its actual branch state before resuming.
- Preserve the accepted intent in `explore-notes.md`, `alignment.md`, BR-2 and X-T33. New design must reconcile prior decisions with the current Lua rule contract and BL-B174; do not assume the old design still applies.
- Complete earlier design, decisions D1–D9 and stage details: `git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/brain-tool-calls/plan.md`.

### Decisions Requiring User Input

**Answered 2026-11-01 (user, verbatim):** *"1,2,4 - as recommended / 3 - ok, let's try these"*.
U1, U2 and U4 take the recommendation; U3's wording is accepted as a first try, to be adjusted from
flight.

- **U1: unprefixed speech that the phrasebook and the free-text grammar both miss.** Today it goes to
  the brain, and is silent under the default client.
  - **Recommend:** never call the model without the wake word. Answer deterministically: "which
    one?" if the code found several candidates, otherwise "say again".
  - Why: it follows A4 (the pilot picks fast or slow by how he speaks) and A10 (avoid unnecessary
    model calls).
  - Effect: supersedes inbound-speech Decision 4 REVISED AGAIN's implicit second route.
  - **U1 REVISED for voice by `[[BL-B174]]` (2026-12-18).** A voice clip that audio-adapter could
    not place but for which it offers step-4 template lines goes to the brain's small model as a
    *template pick* (choose one offered line or none), not "say again" — user: verb-lost garbles act
    too (*"yes"*, `plans/bl-b174-brain-template-pick/alignment.md`). Typed lines and clips with no
    candidates keep U1 as written. The pick never writes a value and runs in its own brain-layer
    job slot (`plans/bl-b174-brain-template-pick/plan.md` C1/D2/D5).
- **U2: weapons and sight commands in free speech.** A2 says "read back and do". A1 says weapons
  employment is unlikely, and the pilot owns weapon deployment.
  - **Recommend** excluding `engage`, `disengage`, `weapons_armed`, `weapons_safe`, `observ_on`,
    `observ_off` and `point` from the brain in BR-2. The answer is "Unable, fixed command only." and
    the fixed phrase still works instantly. This can be relaxed later per token.
  - Flight commands are excluded regardless (A8).
- **U3: wording for the new lines.** Recommended:
  - "Unable, no brain." (yours, verbatim);
  - "Unable, no answer." (budget ran out);
  - "Unable, don't know that place.";
  - "Unable, don't know." (no tool answers it, e.g. loadout);
  - "Unable, fixed command only." (U2 and flight).
- **U4: fold `[[BR-B2]]` (Content-Length guard) and `[[BR-B3]]` (Ollama read cap) into Stage 2?**
  BR-2 multiplies the traffic through both. Each fix is about 20 lines, and BR-B2's fix already
  exists in audio-adapter. **Recommend yes.**
