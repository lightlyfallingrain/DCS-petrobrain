# BR-2 — brain tool calls: alignment

## Goal check — 2026-10-31

**Verdict:** CONCERNS

Run with no Explore beforehand: the user went straight to alignment (*"Getting these right at goal
and plan stage is important"*, 2026-10-31). So the questions at the end matter more than the findings.
Most of the open assumptions below can only be settled by the user.

### Why

The pilot can already get Petrovich to act by using the right phrase (about 90 command tokens,
answered in under a second). He cannot yet talk to him the way he would talk to a human front-seater:
in his own words, naming things by landmark or by what was seen earlier, asking what is out there,
following up on something said a minute ago. BR-2 lets the speech that falls outside the phrasebook
be **acted on or answered**, so the pilot can keep his eyes out and his hands on the controls
without having to recall the exact wording.

Second why: *"tools to query data or command/reply"* is the mechanism. The purpose is that
**Petrovich understands what the pilot means and responds as a crewmate would: he does it, asks one
short question, or says why he can't.** Tools are only how the brain finds out what he knows and
reaches what he can do. So the plan is judged by what the pilot hears and sees happen, not by how
many tools are dispatchable.

### Player expectations

- **E1 — The phrasebook is untouched.** Anything that matches a command today behaves exactly as it
  does today: same action, same readback, same sub-second timing, with no model in the way. The brain
  never slows down or second-guesses a clear phrasebook command.
- **E2 — Heard speech always gets an answer.** Speech the phrasebook does not cover, but a competent
  crewmate would understand, gets one of four answers: Petrovich does it, asks "confirm `<command>`?",
  asks "which one, A or B?", or says "unable, `<reason>`". Speech that was heard is never met with
  silence, and he never guesses.
- **E3 — A brain-carried command has the same effect as the phrasebook command.** *"Keep an eye on
  the tank by the village"* leaves the same watch, the same target state, the same readback and the
  same orange marker as selecting that tank and saying "watch". `cancel`, `drop target` and `silence`
  work on it in the same way. The pilot cannot tell which path carried it out, except that it took
  longer.
- **E4 — Questions are answered from what Petrovich knows.** *"Where's the Shilka?"*, *"anything near
  the bridge?"*, *"what did we mark?"* are answered from what he has seen, what he remembers and the
  map, in his usual callout register: clock, range, landmark. He says how old the information is
  (*"not seen for four minutes"*) and says when he has lost the contact. He never mentions anything
  he could not have perceived.
- **E5 — Answers are current when spoken.** A short brain answer arrives within a couple of seconds.
  A longer one is preceded by "stand by". When it is spoken it still fits: bearings and ranges are as
  of the moment he says them, not the moment he was asked; he does not act on a contact that has gone
  ("lost him"); and he does not answer a question the pilot has since replaced.
- **E6 — Danger comes first.** Brain work never delays, masks or talks over a threat callout or
  attack-run guidance. Active danger always pre-empts.
- **E7 — Consequential actions need the pilot's word.** Arming weapons, launching the ATGM or taking
  the controls never starts on the brain's interpretation alone: the pilot either used the explicit
  phrase or confirmed. *(Agent's assumption. See Q2.)*
- **E8 — The pilot knows when the brain is unavailable.** If it is down or wedged, every phrasebook
  command still works, and the pilot can tell that free speech is not available. *(How loud: Q6.)*
- **E9 — The pilot's notes stay the pilot's.** Something the pilot asked Petrovich to remember in his
  own words comes back later as the pilot's note, never as something Petrovich saw.

### Open assumptions

- **Where a brain command lands.** Serves the why: the brain fills the same command and slots the
  voice path uses, and `CrewConsole.handle_command` executes it, so E3 holds by construction. Would
  not serve it: brain commands executed through `TOOL_SET`'s own write tools (`set_attention`,
  `watch_area`, `scan_area`), a second, narrower action surface whose effects differ from the
  phrasebook's (Finding 1).
- **Who words the reply.** Serves the why: the brain decides the content, and body renders it from
  data in the callout register (D5 as it stands), so every fact spoken came from a tool result.
  Would not serve it: free model prose. It is slower, can be wordy, and can add a fact that is in no
  tool result. Only the user can say whether he wants the model's own voice (Q3).
- **When the brain gets an utterance.** Serves the why: deterministic first, with the brain taking
  only what the phrasebook could not use. Would not serve it: every utterance going through the
  model. Undecided: a matched command whose extra words were dropped, such as *"report south of
  Gemerek"*, which today degrades to a bare report (Q4).
- **Act or confirm.** Serves the why: the brain acts and reads back when the pilot's words resolve
  cleanly and the action is ordinary, and confirms when its evidence is weak or the action is
  consequential. Would not serve it: "confirm?" on every brain command. Today's sortie feedback shows
  what that costs (*"having to confirm a command many times per mission is very annoying"*,
  2026-10-31).
- **Which tools are exposed.** Serves the why: tools that answer a question the pilot would ask, or
  carry a command he would give. Would not serve it: bookkeeping exposed because it is in the
  registry, such as `acknowledge_event` and `poll_events`, which the pilot never asks for.
- **What "data" is.** Serves the why: belief, mission memory, and the world model's map knowledge,
  which the crew legitimately has. Would not serve it: DCS truth, or anything mission-author-only.
- **Conversation state.** Serves the why, if the user wants it: *"still there?"* resolves to the unit
  the pilot asked about two minutes ago (explore notes §4 put this in scope, with BL-8's memory).
  Would not serve it: every utterance treated as stateless, while the plan claims to be
  conversational. Whether it is in BR-2 is a question (Q7).
- **Initiative.** Serves the why: the brain acts only in answer to the pilot. Danger reporting stays
  deterministic, and unrequested advisory stays deferred (explore notes, *"requested advisory, not
  autonomous advisory"*). Would not serve it: the brain volunteering actions or advice.
- **Flight commands (BL-16, checked in parallel).** Serves the why: numeric flight commands
  (*"turn heading 3 1 5"*, *"hold 200 m"*) stay in the phrasebook, and handover (*"you have
  controls"*) is only ever the explicit phrase. Would not serve it: the controls changing hands
  because the brain read a sentence that way (Q8).

### Findings

1. **A brain command has to land on the pilot's command surface, and `TOOL_SET` is not that
   surface.** Lens: unit of action.
   - *Assumption:* BR-2's entry frames the job as *"wire a real tool-call path to `TOOL_SET`"*, so
     "command" would mean calling the registry's write tools.
   - *In the code:* `TOOL_SET`'s 17 entries are queries plus `set_attention`, `watch_area`,
     `scan_area`, `cancel_task`, `remember_location` and `acknowledge_event`. The pilot's commands
     (`engage`, `select target`, `step`, `follow`, `point`, `report`, `silence`, `observ on/off`,
     `weapons armed/safe`) are handlers behind `CrewConsole.handle_command` and are not in
     `TOOL_SET`. Where the two overlap, they differ. The voice "watch" builds a `watch_contact_task`
     with a readback and deferral, while the tool `set_attention` only sets a mark. `scan_area`'s own
     description says it *"does NOT aim Petrovich at that area"*. A pilot who says *"check the
     bridge"* expects him to look there.
   - *The pilot would see:* a brain-understood "watch that tank" that marks the tank but does not
     behave like his own "watch" (no readback, a different cancel), or a "look over there" after
     which Petrovich's eyes keep to his own scan.
   - *Grounded in:* the code, and BL-13's existing design: *"When free speech arrives, the brain's
     job is filling these same five slots from open text and calling the same handler — not a new
     schema."*
   - *Suggests:* the plan states plainly what a brain command executes, and E3 is its acceptance
     test. Query tools and command execution are two different questions, and should not be forced
     through one registry.

   ```mermaid
   flowchart LR
     V[Pilot speech] --> M{phrasebook match?}
     M -- yes --> H[handle_command + slots]
     M -- no / wake word --> B[brain: query tools to resolve]
     B -- command --> H
     B -- answer --> R[body renders in callout register]
     B -- unsure --> Q[confirm? / which one? / unable]
     H --> A[same action, same readback]
   ```

2. **The phrasebook already carries the sorties, so the brain's value lies in the gap, and the gap
   has not been named.** Lenses: purpose; would the pilot notice.
   - *Assumption:* there is a body of free speech waiting for a brain that can act.
   - *In the logs:* the 2026-10-15 pending-flight audit found that in all three sorties *"every
     utterance matched a known command token … nothing ever fell through to the brain-layer
     escalation path. The free-text/model path has still never been heard live."* The default
     `--brain-client` is still `debug`, which is silent. BR-1.1 and BR-1.2 are both `#needs-flight`.
   - *The pilot would see:* nothing different, if what BR-2 covers is what he already says in
     phrasebook form. He would see a large difference if it covers what he holds back today:
     landmarks (BL-13 Stage 5's open-vocabulary slot), memory, follow-ups, and questions.
   - *Grounded in:* `docs/acceptance/2026-10-15-pending-flight-audit.md`; `body.py`'s
     `--brain-client` default.
   - *Suggests:* take three to five real utterances from the user (Q1) and use them as BR-2's
     acceptance set. BR-2 will also be the first time the pilot hears the brain path at all, so its
     first flight tests BR-1 too.

3. **"Reply" reopens D5, and the documents disagree about it.** Lenses: crew sense; bounded
   knowledge.
   - *In the plan:* D5 says *"the model never phrases anything"*: replies are body templates over
     tool data, which is what guarantees that nothing spoken is invented. BR-1.2's acceptance card
     calls its flight *"the first flight where the pilot hears the model's own language"*.
   - *The pilot would see:* with templates, answers that sound like his callouts and arrive fast.
     With model prose, a more natural voice that is slower and can carry a detail no tool returned
     (*"moving east"* when nothing measured motion).
   - *Grounded in:* `plans/brain-layer/plan.md` D5; `brain-layer/ROADMAP/BR-1.2.md`.
   - *Suggests:* the user decides (Q3). Either way, every fact spoken must trace to a tool result.

4. **Some commands are the pilot's to give and should not start on the brain's reading.** Lens:
   whose job.
   - *In the code:* the dispatcher carries `weapons armed/safe`, `engage` (missiles) and `observ
     on/off`. BL-16 will add the handover of the controls. The pilot owns weapon deployment and
     flying (root `CLAUDE.md`, "Whose job is whose").
   - *The pilot would see:* if a misheard or loosely worded sentence arms weapons or takes the
     controls, the crew has crossed its own boundary.
   - *Grounded in:* project invariant (whose job), plus BL-16's *"Handover is spoken only"*.
     *Which* actions count as consequential is the agent's reading: Q2.

5. **Latency and the single voice are both shared.** Lenses: the envelope; crew sense.
   - *In the plan:* the user set the budgets: fast for simple things, *"5–10 s acceptable"* for
     judgement, with "stand by" (explore notes §1). Ollama serialises generation, so one slow reply
     can delay the next utterances (BR-1.2, APPROVED — MONITOR). A tool-calling turn is several
     generations, never measured.
   - *The pilot would see:* in a defensive turn under AAA, *"where's the Shilka?"* answered three
     seconds later. That is acceptable only if the bearing is the bearing *then* (E5) and no threat
     callout queued behind it (E6).
   - *Grounded in:* the user's own words, explore notes §1 and §5.

6. **The first write tool needs a provenance line in what the pilot hears back.** Lens: bounded
   knowledge.
   - *In the code:* `remember_location(label=...)` is the only free text in mission memory that the
     brain controls. A label written once is handed back later by `recall_memory` with no mark that
     a model wrote it.
   - *The pilot would see:* *"AAA marked here"*, recalled ten minutes later as if Petrovich had
     seen AAA there.
   - *Grounded in:* `[[BL-B79]]`, which closes inside BR-2.

7. **Vignette: "anything near the bridge?"** Lenses: world truth; the non-obvious case.
   - `find_place` is a plain substring match over named places, and most bridges on a DCS map are
     not named places. The honest answer is *"which bridge?"* or *"unable, don't know that place"*.
     A guessed bridge, or a scan that doesn't look there (Finding 1), would be dishonest. If the
     answer is "nothing", it must mean *"nothing seen"*, never *"confirmed empty"*. `scan_area`'s
     description already draws that line, and the spoken answer has to keep it.
   - *Grounded in:* the `TOOL_SET` descriptions for `find_place` and `scan_area`.

**Mock exchanges**, for the user to correct. They are drawn, not designed:

| pilot says | brain does | Petrovich says |
|---|---|---|
| "Keep an eye on the tank by the village" | `find_contact("tank")` → 2 candidates → the words *"by the village"* single one out → command `watch` on it | "Watching T-72, 10 o'clock, 2 km, by Gemerek." *(identical to the phrasebook path)* |
| "Where's that Shilka?" | `find_contact`, then `get_contact_history` → last seen 4 min ago | "Shilka, last seen four minutes ago, 2 o'clock, 3 km, south of the road. Not seen since." |
| "Take out that BTR" | resolves to `engage missiles` on the BTR | "Confirm engage missiles, BTR, 12 o'clock, 1.8 km?" *(or act directly? Q2)* |
| "Remember this spot, AAA fired from the ridge" | `remember_location(ownship, label="AAA from ridge")` | "Marked." *Later:* "Your mark, AAA from ridge, 6 o'clock, 4 km." |
| "Anything near the bridge?" | `find_place("bridge")` → nothing named | "Which bridge?" / "Unable, don't know that place." |
| "Still there?" *(2 min after "watch him")* | needs conversation state | "Still on him, 11 o'clock, 1.5 km." *(only if Q7 says this milestone)* |

### Questions for the user

1. In your last few sorties, what did you want to say to Petrovich that the phrasebook couldn't take?
   Two or three real examples are worth more than any list we could draw up.
2. When the brain understands a command given in your own words, should Petrovich just do it and read
   it back, or always ask "confirm?" first? Does that change for weapons, ATGM launch, or the
   controls?
3. When he answers a question, should he sound like his callouts do now (fixed phrasing: clock,
   range, landmark), or do you want the model's own sentences, accepting that they are slower and
   sometimes wordier?
4. When a phrasebook command carries words it couldn't use (*"report south of Gemerek"*), should it
   still act at once and drop them, or wait a second or two for the brain so the extra words count?
5. How long can a free-speech answer take before it's no use to you in flight, and is "stand by" what
   you want to hear while you wait?
6. If the brain isn't running and you say something only it could handle, should Petrovich tell you
   so loudly, as he does when the world model isn't loaded, or just say "unable"?
7. *"Keep an eye on him"* … two minutes … *"Still there?"* Should "him" carry over in this milestone,
   or later?
8. For flying (BL-16): should *"turn heading 3 1 5"* stay phrasebook-only? Is there anything, such as
   *"come left a bit"* or *"get us behind that ridge"*, that you'd expect the brain to turn into a
   flight command? Should *"you have controls"* ever be accepted from free speech?
9. If the brain notes something for you (*"remember this, AAA here"*), should it come back later
   clearly as your note rather than as something Petrovich saw?
10. After this milestone, does the brain ever act on its own initiative, or only ever when you have
    spoken?

## Plan check — 2026-10-31

**Verdict:** ALIGNED

Every E and every A traces to a named decision, and every open assumption from the goal check is
settled the way the why serves, not just left silent. This is a clean trace: the plan's own "What
exists today" section independently rediscovers the goal check's Finding 1 (the Shilka case) and
fixes it by construction (D4), rather than planning around it.

| expectation | stage | status |
|---|---|---|
| E1 — phrasebook untouched | D4 / Stage 1 | met, as amended by A4 — unprefixed speech is unchanged; a wake-prefixed phrasebook phrase now takes the slow path **by the pilot's own choice** (A4), which the architect flags itself as R7. That reading is faithful: A4's verbatim answer is "Key brain on 'Petrovich, ...'" and the user already set this routing once before, independently, 2026-10-25 (`docs/acceptance/2026-10-20-sortie-feedback.md`, "F2 — the edge decided": *"a leading wake word sends the whole transmission to the brain, command phrasing or not"*). The plan does not weaken E1; it applies the user's own standing decision to it. |
| E2 — heard speech always answered | D4 (U1), D9 | met — budget expiry speaks `unable NO_ANSWER` rather than discarding silently (today's defect); U1's unprefixed-fallthrough is deterministic ("which one?" / "say again"), never silence. |
| E3 — brain command = phrasebook effect | D5, D3, Stage 3 | met — dispatch is through `handle_command` with a `Mention` planted first; Stage 3 adds an explicit differential test (brain path vs. phrasebook path, same belief state, must match). |
| E4 — answers from what Petrovich knows, bounded | D5, D7 | met — query tools wrap only belief/mission-memory/world-model; `ToolObservation` carries no raw coordinates; freshness phrasing ("not seen for four minutes") is in `contacts()`. |
| E5 — answers current when spoken | D1, D3, D4(revalidation) | met — positions re-rendered at speech time via the existing `_speak_or_defer` lane; superseded turns drop silently (newest wins); a gone contact gets "lost him". |
| E6 — danger first | D6 | met — threat callouts stay deterministic and never touch Ollama; `drain_brain` runs after `drain_events`; at most one tool execution per poll. |
| E7 — consequential actions need the pilot's word | U2 | met, pending the user's sign-off on U2 — weapons/sight tokens are excluded from `BRAIN_COMMANDS` entirely (not merely confirmed), which is stronger than E7 asked for and consistent with root `CLAUDE.md`'s "whose job" invariant and A1's own "not likely weapons employment." Not a contradiction of A2 ("read back and do") — A2 describes behaviour for commands the brain is allowed to carry; U2 decides which commands those are. |
| E8 — pilot knows brain is unavailable | D4, A6 | met — "Unable, no brain." verbatim, on `available()` false. |
| E9 — pilot's notes stay the pilot's | D8 | met — label is a verbatim contiguous run of the pilot's own words, body-validated; closes `[[BL-B79]]` by construction rather than by flag. |

### Open assumptions (goal check) — all settled, and checked against the plan

All nine (command landing surface, who words the reply, when the brain gets an utterance, act-or-
confirm, which tools are exposed, what "data" is, conversation state, initiative, flight commands)
are settled by a named decision (D1–D9) or an explicit, flagged user decision (U1–U4), not left to
default. None is settled the way the goal check's "would not serve it" column describes.

### Findings

No finding rises to a plan defect. Two things worth the user's eyes, both already named by the
architect as open decisions rather than buried:

1. **U2's exclusion is a judgment call the plan makes for the user, not yet confirmed.** Lens:
   whose job.
   - The goal check's E7 was explicitly the agent's own assumption (flagged Q2, never answered by
     the user directly — A1 only said weapons employment was "not likely"). The plan resolves Q2 by
     excluding the whole class rather than asking the user to pick confirm-vs-exclude. The exclusion
     reads as the safer, more conservative choice and matches a project invariant, but it is still a
     choice made on the user's behalf that Q2 asked them to make. Worth a one-line confirmation
     rather than treating it as settled.
   - *Suggests:* ask U2 directly in the test card, don't let it ship as a quiet default.

2. **U1 is better supported by existing user direction than the plan states.** Lens: evidence.
   - The plan recommends U1 (no model call on unprefixed, unanchored speech) as the architect's own
     judgment. A graph check (`gq.sh`) surfaces `plans/inbound-speech/plan.md`'s 2026-09-19
     "Two-tier routing" design note, user-directed: unprefixed speech is "a command, matched against
     this vocabulary" — no third path to the brain is described for unprefixed text at all. This
     makes U1 not just consistent with A4/A10 but arguably the originally-intended design, which
     strengthens the recommendation rather than leaving it a toss-up. Not a plan defect — a reason
     to expect the user to say yes quickly.

### Questions for the user

- Confirm U1 (never call the model without the wake word; deterministic "which one?"/"say again"
  on unprefixed fallthrough) — supported by the 2026-09-19 two-tier routing direction above.
- Confirm U2 (exclude weapons/sight/flight tokens from the brain entirely in BR-2, "Unable, fixed
  command only.") rather than confirm-before-acting on them.
- Confirm U3's wording and U4 (fold BR-B2/BR-B3 into Stage 2).

## Goal check — 2026-11-16 (Stage 5 free text, reprioritised)

**Verdict:** CONCERNS

Re-check after the first live brain flight and two explore rounds
(`docs/acceptance/2026-11-16-br2-brain-sortie-feedback.md`). The user moved Stage 5 (`say`, free
text) to first priority. The goal itself is sound and well specified by the pilot's own examples.
The concerns are about four assumptions that a planner would fill in the obvious way, each of which
breaks a named expectation below: D7's `say` rule as written, the source of "briefed" units, who
orders a list "by danger", and what "the complete tool set" means.

**What still holds from 2026-10-31.** The first why (Petrovich understands what the pilot means and
responds as a crewmate would) and E1–E9 all stand, read with A4 (wake word routes to the brain) and
U2 (weapons/sight/flight fixed-phrase only). The changes are E4's register and Stage 5's gate. E4's
"clock, range, landmark" register is now the pilot's own rule, not the agent's mock. The 10-31
Effort/value gate on Stage 5 ("build only after a flight shows which questions the templates cannot
carry") is now answered by the pilot directly: his four examples are those questions.

**Settled 2026-11-16 mid-check (user, relayed):** *"IFF is not build yet, we don't yet know the
difference between friendly and enemy unit. Will later."* So friendlies are a stated **future** need
that depends on IFF (`[[BL-B12]]`), not a Stage 5 expectation. E13 below sets what free text must
do in the meantime.

### Why

The phrasebook already gives the pilot fast, single-fact answers ("report left", "where's the
Shilka"). What he cannot get today is the answer a front-seater gives to a **question that crosses
sources**: what is ahead on the leg, where the air defences are, what lies between us and the
target. Such an answer combines what Petrovich has seen, what the briefing said to expect, the
route and the big terrain into one short spoken sentence. That is the advance warning that lets the
pilot avoid a threat or advance cautiously (*"That's how you get an advance warning and can either
avoid or cautiously advance"*). The second purpose is the **complex command**: carry an
instruction ("scan along the route to waypoint 3") that the pilot would otherwise have to break
into several phrasebook commands himself.

Second why: free text is not the point in itself. The point is **one spoken answer the pilot can
act on without asking a follow-up**, so he keeps his eyes out and his hands on the controls. The
model's prose is the glue that makes several facts read as one answer. The facts inside it are
still Petrovich's bounded knowledge, each tagged with how he knows it.

### Player expectations

E1–E9 (2026-10-31) still hold. New, numbered on from them:

- **E10: A cross-source question gets one direct answer.** Each of *"where are air defences?"*,
  *"where is our next waypoint?"* and *"what lies between us and the target area?"* gets one short
  spoken answer that responds to that question. It is not a dump of tool results, and it is not
  "which one?" unless the question really names one thing ambiguously.
- **E11: Every position in it is clock and distance, as of the moment he says it.** A landmark is
  added where it helps: big terrain and villages, never roads (*"11 o'clock, south of village"*;
  *"Always o'clock and distance, but landmark reference is good additional info"*). A waypoint is
  given as a compass heading in degrees plus distance (*"315 degrees, 12 km"*). The pilot never
  hears `OP_*` codes, certainty jargon, "last seen 32s ago" or one-decimal kilometres.
- **E12: He always says how he knows.** Each item is spoken as either **seen** or **briefed /
  expected, not seen**. Remembered items are distinguished from currently seen ones by E14. A
  briefed unit is never voiced as if seen; a seen unit is never voiced as if the briefing had
  confirmed it. The pilot's own example carries this: *"suspected enemy position beyond ridge 2 km
  not seen"*.
- **E13: No friend or foe unless a source says it.** Until IFF exists, a **seen** unit is named by
  type only ("SAM", "truck", "ground"), with no "friendly", "enemy" or "hostile". A **briefed** unit
  may carry the side the briefing gave it, as briefed. The model never infers a side from where a
  unit stands or what it is near.
- **E14: Lists are short, most dangerous first, and he says "nothing" when there is nothing.**
  "Most dangerous" means what could engage us from where it is: type, range, and whether it is
  tracking us. This follows the pilot's own threat-levels table (`docs/concept/threat-levels.md`),
  not distance alone and not the model's own sense. A seen SA-13 at 4 km comes before a truck at
  1 km.
- **E15: A complex command does what the pilot's own commands do.** *"Scan along the route to
  waypoint 3"* gets "scanning", and Petrovich then **actually looks** over that leg's sector (ahead
  if WP3 is next; the clock sector of the WP2→WP3 leg if it is later). He uses the same scan, the
  same readback and the same cancel as the phrasebook scan, then reports what he found there.
- **E16: "Stand by", then the answer, without holding the channel against danger.** The answer
  comes 2–6 s after "stand by" (the pilot accepted this). An urgent callout always cuts in. Whatever
  of the answer is spoken after an interruption is current or is not spoken at all.
- **E17: When he cannot answer, he says so.** If some or all of the answer is unknown, he says so
  ("no briefed threats", "unable, don't know that place"). If the model is wrong or slow, the answer
  degrades to a template answer or "unable". It never becomes silence (E2) and never invents a
  unit, place or number to fill the gap.
- **E18: Phrasebook-shaped questions asked through the brain give the phrasebook's content.**
  *"What do you see on the left"* reports left-side contacts, or "nothing", as a short list of the
  most important. Every phrasebook command is reachable through the brain, within U2/A8. A "which
  one" names each option by position and type (explore round 1, answers 1–2). These are the
  basic-function tests.
- **E19: It stays inside Petrovich's job.** He gives information the pilot uses to navigate, evade
  and attack: a heading to a waypoint, where the threats are. He does not tell the pilot how to fly
  or when to fire, and he speaks only when asked (A10).

### Open assumptions

- **What a model-written sentence may contain (D7).**
  - Serves the why: the model writes the sentence's shape and order, and every number, clock word,
    heading and side word in it is filled in by code at speech time, attached to the fact it
    belongs to (E11, E12, E16).
  - Would not: D7 kept as written. Under D7 the cited contacts are spoken first and the model's
    sentence is glue after them, cites are contacts only, and digits are banned outright. That
    cannot carry a briefed unit's position, a lake's distance, or "315 degrees" (Finding 1).
  - Also would not: lifting the digit ban so the model types positions itself (stale or invented
    bearings).
- **Where "briefed" units come from.**
  - Serves the why: what the briefing told the crew, each with a position good enough for clock and
    distance.
  - Would not: the compact artifact's `expected_threats` used as is (Finding 2).
- **Who orders "by danger".**
  - Serves the why: code, by the pilot's own threat-levels criteria (type, range, envelope,
    tracking).
  - Would not: the model sorting (nondeterministic, and against D2's "no ranking"), or a sort by
    range.
- **What "the complete tool set" means.**
  - Serves the why: every query the brain needs to learn what Petrovich knows (now including route,
    waypoint progress and briefed units), plus every pilot command within U2/A8, the scan family
    included.
  - Would not: exposing `TOOL_SET`'s own `scan_area`/`watch_area`/`set_attention`. 2026-10-31
    Finding 1 showed their effects differ from the pilot's commands.
  - Also would not: reading "complete" as reopening weapons and flight.
- **Freshness in free text.**
  - Serves the why: a unit not currently seen is marked as such in crew words ("not seen for two
    minutes" or "seen earlier").
  - Would not: dropping freshness so a two-minute-old Shilka sounds current, or speaking seconds
    (the pilot rejected "last seen 32s ago" for which-one options).
  - The exact wording is the user's (Q7).
- **What "target / target area" is for a corridor question.**
  - Serves the why: whatever the pilot named, or else the mission's target, located.
  - Would not: the last route waypoint, which is often egress or home.
  - The compact artifact gives no located target: `key_locations` has no position, and phases only
    index waypoints. So this has to be decided rather than defaulted (Q6).
- **What a list's membership depends on.**
  - Serves the why: for a category question ("air defences"), which items are in the answer comes
    from tool results, not from the model remembering to mention each one (Finding 6).
  - Would not: a validator that checks only what was *said* is true. That catches invention but
    not omission.
- **How long a spoken answer may run.**
  - Serves the why: short, with the pilot's examples (15–25 words) as the upper size, and "and N
    more" past that.
  - Would not: a complete answer that holds the channel for 15 s in a hover (Finding 5, Q4).
- **Route-scan extent and when its report comes.**
  - Serves the why: the leg's sector, out to roughly the waypoint's distance, with a report when
    the scan completes (*"scan ahead up to WP3 distance and report what you see"*).
  - Would not: an unbounded wedge that reports contacts far past the leg, or "scanning" with
    nothing after it.

### Findings

1. **D7's `say`, as written, cannot speak three of the pilot's four examples.** Lens: purpose,
   crew sense.

   | pilot's example | what the answer needs | D7 `say` as written |
   |---|---|---|
   | next waypoint → *"heading x, y km"* | a compass heading and a distance | digits banned; a waypoint is not a cite |
   | air defences → *"AAA at 11 o'clock, south of village, long range SAM at …"* | a position per item, interleaved, ordered by danger | contacts spoken first as a block, glue after; ordering left to the model |
   | between us and target → *"…suspected enemy position beyond ridge 2 km not seen, lake at 4 km…"* | positions of briefed units and terrain features, with provenance | cites are contacts only; briefed units and places cannot be cited |
   | scan route to WP3 → *"scanning"* | a command, then a report | fine: this is a command, not `say` |

   - *Assumption:* D7's `say` rule carries over unchanged now that Stage 5 is first.
   - *In the plan:* D7 forbids digits, clock words and range units in `say`, and speaks the cited
     contacts first through `contacts(cites)`.
   - *The pilot would see:* "AAA, 11 o'clock, 3 km. Long range SAM, 2 o'clock, 8 km." followed by a
     sentence with no positions in it, and no way to say where the waypoint or the briefed
     position is.
   - *Grounded in:* the pilot's verbatim examples (feedback doc, explore rounds 1–2), and D7.
   - *Suggests:* keep D7's **principle**, since it is exactly what E11, E12 and E16 need: the model
     never authors a number, positions are rendered at speech time, and nothing is spoken that no
     tool returned. Drop its **shape**. Positions, headings and provenance words sit inside the
     sentence beside the fact they belong to, and they cover briefed units, places and waypoints as
     well as contacts. How is Architect's.

2. **"Briefed" has no fit source today, and the obvious one leaks author-only knowledge.** Lens:
   bounded knowledge, world truth.
   - *Assumption:* "the artifact carries `expected_threats` from the briefing", so briefed units are
     available.
   - *In the code:*
     - (a) body-layer parses only `phases`, `route` and `theatre` from the compact artifact
       (`belief/mission_phase.py`), so `expected_threats` never reaches body.
     - (b) Each entry is a `"kind: model prose"` string with no position (`Threat.area_ref` is
       always `None`). Clock and distance would have to be recovered from a place name inside
       model prose.
     - (c) MI-4 builds `known_threats` from the briefing text **and** from
       `filter/threat_signals.py`, which reads every **hidden / late-activation** group and hands
       the model its type and nearest place as *"possible threats reported near named places"*.
       `docs/concept/MISSION_INTERPRETER.md` lists *"future ambushes"* and *"exact hidden enemy
       locations"* as knowledge the crew must not have. `plans/mission-interpreter/plan.md` allowed a
       late-activation group to inform expectations only *"from `trigrules`/briefing text"*. The
       implementation uses the group's own position.
   - *The pilot would see:* Petrovich warning of "SAM expected near Gemerek, not seen", which is
     the mission author's hidden ambush and appears in no briefing the pilot read. Or, if the
     source is dropped, briefed threats with no clock or distance at all.
   - *Grounded in:* the code above and the concept doc. Whether the pilot considers MI-5's
     pre-mission threat confirmation (which already shows these to him at the console) to be "the
     briefing" is his call (Q1).
   - *Suggests:* briefed units are a real Stage 5 input that does not exist yet in usable form.
     State it in the plan as a dependency. Do not assume it is there.

3. **Provenance cannot be left to the model's wording.** Lens: bounded knowledge, crew sense.
   - *Assumption:* the prompt tells the model to say "briefed" or "not seen", and it does.
   - *In the sim:* a 4B model drops qualifiers. "SAM, 11 o'clock, 9 km" and "SAM expected, 11
     o'clock, 9 km, not seen" lead to opposite decisions: the first says *it is there*, the
     second says *it may be there*.
   - *The pilot would see:* a briefed position he flies around as a confirmed one, or the reverse.
   - *Grounded in:* the pilot's own example (*"not seen"*), E12, and BR-2's standing "code owns
     truth" rule.
   - *Suggests:* the seen/briefed tag travels with the fact the way the position does, so it cannot
     be dropped by phrasing.

4. **Friend or foe: only what a source says (IFF not built, user 2026-11-16).** Lens: bounded
   knowledge, unit of action.
   - *Assumption:* the pilot's example *"Friendly units near village at 1 o'clock"* is a Stage 5
     answer.
   - *In the code:* every contact's coalition is unknown (`[[BL-B12]]`, deferred; its user decision
     is to infer coalition from unit type and terrain control, never from DCS truth). The compact
     artifact carries no friendly units at all.
   - *The pilot would see:* the risk is the model joining two facts: vehicles seen at the village
     and a friendly position briefed there become "friendlies at 1 o'clock". If the mission moved
     them, or the briefing was coarse, the pilot holds fire on an enemy, or relaxes near one.
   - *Grounded in:* the user's message today and `[[BL-B12]]`.
   - *Suggests:* E13 for now. Friendlies become a Stage 5+ expectation when IFF and a briefed-side
     source exist. Briefed friendly *positions* (static, from the mission) are a separate, smaller
     thing the user may want earlier (Q2).

5. **Vignette: a hover behind a ridge, "Petrovich, where are the air defences?"** Lens: the
   envelope, non-obvious case.
   - *Situation:* 30 m AGL, unmasking soon. A Shilka was seen 2 min ago at 2 km, now masked by the
     ridge. An SA-13 is seen now at 4 km. An SA-8 is briefed near Gemerek at 9 km.
   - *The answer the why wants:* "Stand by." … "SA-13, 1 o'clock, 4 km. Shilka, 3 o'clock, 2 km,
     not seen for two minutes. SAM expected near Gemerek, 11 o'clock, 9 km, not seen." That is
     about 25 words, roughly 8–10 s of speech.
   - *What can go wrong:*
     - The Shilka is left out because it is not "currently visible". It is the one that will engage
       first on unmasking (E14, Finding 6).
     - The list is ordered by range, putting the Shilka first, or by the model's taste.
     - "Missile launch, 1 o'clock" cuts in at word 12. The remainder is then either spoken stale or
       lost without the pilot knowing (E16).
   - *Grounded in:* the pilot's example and the operating envelope. The interruption behaviour is
     the user's (Q3).

6. **Omission is the dangerous model error, and the D3/D7 validators do not catch it.** Lens:
   non-obvious case.
   - *Assumption:* "every fact spoken traces to a tool result" makes free text safe.
   - *In the plan:* the validators reject what is *said* but untrue: unoffered refs, invented
     numbers.
   - *The pilot would see:* a correct-sounding air-defence list that is missing one. That is
     indistinguishable from a complete list.
   - *Grounded in:* E14 and E17, and the pilot's *"If there's nothing, say so"* (an empty answer
     must mean nothing was found, not nothing was mentioned).
   - *Suggests:* for a category question, which items are in the list is fixed by code from tool
     results, and the model words it. The plan should state how a dropped item is noticed.

7. **Route scan: the command exists for the pilot, not yet for the brain.** Lens: whose job, unit
   of action.
   - *In the code:* the phrasebook's scan family (`scan_ahead/left/right/full`, `scan_clock_*`,
     `scan_bearing_*`) is not in `BRAIN_COMMANDS`, which has only `report_*`. A scan now steers
     where Petrovich looks (`perception/gaze.py`), so composing it is the right effect.
   - *Assumption to watch:* "complete tool set" filled as `TOOL_SET`'s `scan_area`, which differs
     from the pilot's scan (2026-10-31 Finding 1). Or a leg sector wider than one scan wedge, filled
     as `scan_full`.
   - *Grounded in:* the pilot's *"That would utilize the existing scan tools … scan 12, 1, 2
     o'clock or something like that."*

### Questions for the user

1. Briefed threats today are partly built from the mission's **hidden / late-activation** units,
   turned into "possible threat near ⟨place⟩". Should Petrovich ever voice those in flight, or only
   threats the briefing text itself names? *(Recommend: briefing text only. This matches your "via
   briefing" and the concept doc's no-ambush rule.)*
2. Friendlies wait for IFF. Until then, is it useful for Petrovich to say where **briefed**
   friendlies are, for example "friendlies briefed at Gemerek, 1 o'clock, 3 km", without ever
   calling a seen unit friendly? Or should all of it wait?
3. If a long answer is cut off by an urgent callout, should Petrovich finish it afterwards with the
   positions updated, start it over, or drop it and let you ask again?
4. Is the air-defence list in your example (about four items) the longest answer you want? Past
   that, should he give the top two or three and say "and more"?
5. "By danger" for now: order by what could engage us from where it is (type and range, from your
   threat-levels table). Is that enough until tracking and IFF exist? *(Recommend yes.)*
6. For "between us and the target", what is the target: the one you name, the waypoint where the
   attack phase is, or your selected target?
7. In a free answer, how should Petrovich mark a unit he saw earlier but cannot see now? For
   example "not seen for two minutes", or just "seen earlier"?
8. "Complete tool set": confirm it still stops at the earlier lines, with weapons, sight and flying
   fixed-phrase only. *(Recommend yes; nothing in your examples needs more.)*
9. After "scanning" along a route leg, should he report once when the scan is done, or call
   contacts as he finds them?
