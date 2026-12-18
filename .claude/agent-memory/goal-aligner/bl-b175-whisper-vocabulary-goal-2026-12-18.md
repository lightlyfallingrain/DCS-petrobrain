---
name: bl-b175-whisper-vocabulary-goal-2026-12-18
description: BL-B175 whisper vocabulary goal check — tiers have nothing to cut once IRSA leaves pass 1 (~186/220 tokens); mode = controls + seat; handover words top tier; out-of-mode cuts never spoken as errors. Q1/Q2 pending.
metadata:
  type: project
---

BL-B175 goal check, 2026-12-18 (`plans/bl-b175-whisper-vocabulary/alignment.md`, E1–E10), ALIGNED.

- The pilot-felt value is C (IRSA second pass, re-listen on an unresolved slot) and D (flight clips). B (mode tiers) is insurance: with IRSA out of pass 1 the prompt is ~186 of 220 tokens, so nothing gets cut today.
- "Mode" has two axes: Petrovich has the controls (flight commands) and Petrovich's seat (9K113 only as operator). Handover words are top tier in every mode.
- The only measurement of out-of-mode word removal (2026-11-18 bench) shows it hurting in-mode commands. The user allows removal only "where value is greater", so removal has to show a measured gain.

**Pending — update when the user answers:** Q1 (build B now on a synthetic overflow, or wait for a real one) and Q2 (keep all flight clips, or the last N sorties).

**How to apply:** for a later voice-prompt goal, check the token arithmetic before assuming a mechanism has anything to do yet. Related: [[bl-b171-short-fuzzy-goal-2026-12-17]].
