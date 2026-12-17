---
name: bl-b166-command-repair-goal-2026-12-17
description: BL-B166 voice command repair goal check (CONCERNS) — merge replaces whole value group, "something else" must not include a garbled reply/noise; Q1-Q5 unconfirmed 2026-12-17, update when the user answers
metadata:
  type: project
---

BL-B166 goal check, 2026-12-17 (`plans/bl-b166-command-repair/alignment.md`, E1–E11, verdict CONCERNS).

Why: every attempt adds to what Petrovich already has. The loop costs distance because each retry is matched fresh. The goal is not looser matching.

Fillings that break it: (1) appending the reply to the kept prefix gives `C U 5 5 3 1` for the user's own "5 3 1" example; the reply replaces the group whole. (2) "until I say something else" taken as any non-fitting utterance ends the hold on the pilot's own garbled reply or a whisper noise hallucination ("Subs by …" at 0.84), which is the loop again.

Measured: all six logged say-agains had confidence 0.77–0.91, so they were no-matches, not the confidence bands. Tuning the floors would not touch the complaint.

**Unconfirmed, update when the user answers:** Q1 garbled reply keeps the hold; Q2 short command mid-repair ends it?; Q3 silent expiry vs "disregarded"; Q4 asking for a missing part of target selection once BL-B168 exists; Q5 "say again heading" for short commands.

**How to apply:** when the user states a rule in a few words ("or until I say something else"), test it against the failure case the feature exists for before taking it literally. Related: [[bl-b12-iff-goal-2026-12-16]].
