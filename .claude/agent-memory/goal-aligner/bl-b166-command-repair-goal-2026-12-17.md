---
name: bl-b166-command-repair-goal-2026-12-17
description: BL-B166 voice command repair goal check (CONCERNS) — merge replaces whole value group, "something else" must not include a garbled reply/noise; Q1-Q5 answered 2026-12-17
metadata:
  type: project
---

BL-B166 goal check, 2026-12-17 (`plans/bl-b166-command-repair/alignment.md`, E1–E11, verdict CONCERNS).

Why: every attempt adds to what Petrovich already has. The loop costs distance because each retry is matched fresh. The goal is not looser matching.

Fillings that break it: (1) appending the reply to the kept prefix gives `C U 5 5 3 1` for the user's own "5 3 1" example; the reply replaces the group whole. (2) "until I say something else" taken as any non-fitting utterance ends the hold on the pilot's own garbled reply or a whisper noise hallucination ("Subs by …" at 0.84), which is the loop again.

Measured: all six logged say-agains had confidence 0.77–0.91, so they were no-matches, not the confidence bands. Tuning the floors would not touch the complaint.

**Answered 2026-12-17** (`plans/bl-b166-command-repair/alignment.md`): Q1 yes, a garbled reply keeps the hold; Q2 a short command ends it; Q3 silent drop; Q4 "probably" -- asking for a missing part of a target form is not guessing, settle in BL-B168; Q5 "say again heading". The user then widened the scope: *"Say again is probably not going to help much with words that often get miss-STT'd"* -> sound-alike digits/IRSA and likely-template matching, merged 2026-12-17 (`29058851`).

**How to apply:** when the user states a rule in a few words ("or until I say something else"), test it against the failure case the feature exists for before taking it literally. Related: [[bl-b12-iff-goal-2026-12-16]].
