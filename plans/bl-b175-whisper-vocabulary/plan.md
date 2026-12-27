# BL-B175 — Whisper vocabulary that keeps fitting — plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Requirements: `body-layer/ROADMAP/BL-B175.md` (user's answers, verbatim). Mode: non-agentic
workflow; independent review and DoD before integration.

## Goal

Whisper's prompt keeps fitting its 224-token cap as commands grow, without making in-mode commands
harder to hear: letters move to a targeted second pass, out-of-mode rule words are cut first when
over budget, a failed letter or number slot is re-listened before "say again", and every flight
clip carries enough to re-bench it.

## Scope

- In: first-pass tiers (B), targeted second pass (C), clip-log fields (D), `ics` channel structure (A).
- Out: radio vocabulary (`docs/concept/wingbrain.md`); seat tiers (need categories for the legacy
  9K113 phrases, `[[BL-B173]]`); clip retention (keep all, user decision); tuning constants
  (nothing changes Petrovich's behaviour in body-layer).

## Existing mechanisms reused

| thing | where | change |
|---|---|---|
| token counter, fitter, fail-loud `prompt_truncated` | `whisper_prompt.py` (`[[BL-B130]]`) | tiered by mode |
| prompt cache keyed by rules version | `rule_patterns.CachedRulePromptProvider` | key `(version, modes)` |
| rule `category` on `PUT /rules` | `server`, body-layer `audio_client.put_rules` | plus per-rule `mode` |
| 1.0 s transcript poll | `body.py`, `audio_client.get_transcripts` | plus `?modes=` |
| partial match, step-4 candidates | `rule_patterns.partial_match`, `template_pick` | second-pass triggers |
| clip log, phrase bench | `clip_log.py`, `tools/phrase_bench.py` | second-pass row; `D_tiered`, `--two-pass` |

## Invariants

- **The prompt is never reordered.** Reordering measured worse
  (`audio-adapter/research/2026-11-18-state-hint-bench.md`). Mode only decides what is cut.
- **Nothing is cut while everything fits.** Shipped rules: 187 of 220 tokens, so tiers are dormant
  insurance, proven on a synthetic oversized rule set.
- **Never cut:** framing, static vocabulary (digits 0–9 included), words of modeless rules
  (`always`, `flight_handover`), words of in-mode rules.
- **A mode change never speaks an error.** Overflow is judged at `PUT /rules` over every mode
  combination the rules use (`worst_overflow`).
- **Pass 2 is used only if it completes the same rule**; otherwise pass 1 goes out unchanged.

## Design

```mermaid
flowchart LR
  subgraph BL[body-layer]
    G[gates.py CATEGORY_MODE<br/>flight_control* → flying]
    CS[CrewState: has_controls, seat] -->|active_modes| AC[audio_client]
    G --> AC
  end
  subgraph AA[audio-adapter]
    R[RuleRegistry<br/>rules + mode, current modes] --> P[prompt cache<br/>version, modes]
    P --> F[fit_prompt: no IRSA, tiers] --> W[whisper pass 1] --> MT[match]
    MT --> SP{second_pass trigger?}
    SP -->|yes| W2[whisper pass 2<br/>targeted prompt] --> CH[choose] --> CL[clip log, queue]
    SP -->|no| CL
  end
  AC -->|PUT /rules: id, patterns, category, mode| R
  AC -->|GET poll ?modes=| R
```

Second-pass triggers, read off pass 1's `MatchResult`:

| trigger | when | targeted prompt |
|---|---|---|
| T1 `letters` | a rule with a letter slot matched | rule's fixed words + every value alphabet it uses |
| T2 `missing` | partial match, letter or number slot missing | same |
| T3 `pick` | nothing resolved; best step-4 candidate has a letter slot | same |

Legacy tokens, bare words, addressed clips and complete number matches never trigger (short,
time-critical commands never wait). Digit words include "niner"; a `snail_digits` slot adds "dash".
Pass 2 runs inside `/transcribe`, before the row is queued, so "say again" or the `[[BL-B174]]`
question happens only after pass 2 also failed.

Wire (additive both ways): per-rule `mode` (closed set `KNOWN_MODES`, unknown → 400); poll
`modes` (unknown names ignored, logged once); `/transcribe` `channel` (`ics` only, other → 400).
Body-layer sends `flying` while Petrovich has the controls and `operator` in the front seat;
`operator` ranks nothing yet.

## Co-moving fields

| field | written by | must hold after |
|---|---|---|
| `registry.rules`/`version` | `PUT /rules` | cache misses; `prompt_truncated` from `worst_overflow` over the new rules |
| `registry.modes` | poll | next `/transcribe` fitted for the new modes; no error spoken |
| cached prompt | provider | equals `fit_prompt(rules, modes)` for the current pair |
| `fitter.last` | provider only | unchanged by pass 2, so clip-log `prompt_*` describe pass 1 |
| clip-log `prompt_*`, `modes` | `/transcribe` | read once before pass 1 |

## Stages

| stage | scope | state |
|---|---|---|
| 1 | first pass: IRSA out, tiers, `worst_overflow`, mode/channel on the wire; bench gate | done; U3 |
| 2 | body-layer: `CATEGORY_MODE`, `active_modes`, mode on push and poll | done |
| 3 | second pass, engine prompt override, clip-log row, `--two-pass` bench | done |
| 4 | letter bench: T1/T3 vs pass 1 on recorded letter clips (E5) | **open: waits for U1 recordings** |

## Verification

- Unit: tiers on a synthetic oversized set, handover never cut, digits always in, order preserved,
  triggers fire/never fire, pass-2 selection, override bypasses the provider; body-layer
  `CATEGORY_MODE` covers `GATE_REGISTRY`, poll carries `flying` exactly with controls.
- Bench: `audio-adapter/research/2026-12-18-tiered-prompt-bench.md` (Stages 1 and 3).
- Full checks of both subprojects at DoD.

## Risks

- Removing IRSA from pass 1 shifted two clips onto wrong commands (`[[AA-B9]]`); accepted (U3).
- Letter accuracy (E5) unmeasured until Stage 4.
- Pass 2 adds ~0.5 s to letter commands and failed slots (accepted); two whisper processes can
  overlap briefly.
- One-poll (1.0 s) mode lag after a handover; costs nothing while nothing is cut. Fix if it bites:
  push modes at the handover.

## Decisions Requiring User Input

**Answered (2026-12-18):** *"U1 - ok / U2 - ok"*, *"A"* (U3); U4 answered 2026-12-19: *"U4 - A"*.

- **U1** — letter accuracy measured on a recorded letter set
  (`audio-adapter/tests/fixtures/corpus/bl-b175-letters-phrases.txt`). User records it when able;
  Stage 4 bench follows. Integration of Stages 1–3 does not wait (user, 2026-12-19).
- **U2** — Stage 1 bench line: no new WRONG, ok not below today's prompt.
- **U3** — line missed by one WRONG on bl17-stage3c (+4 ok, −5 miss over both corpora); keep the
  tiered prompt; the two matcher false-accepts are `[[AA-B9]]`.
- **U4** — unbounded unknown-mode set in `server._parse_modes`: **ignore** (low probability, low
  impact; `risk-review.md`).
