# Definition of done

- **Role and verdict.** Independent DoD, light workflow, FAILED at `ecf32854ec7e0fcbc7642c7d0a06a0c1b5b33af2`.
- **Acceptance.** Shipped rules confirm “Dragonfly one to status” reaches wingman 2, “send mark five to Dragonfly one to” selects Dragonfly 12, and “send mark to to to” selects mark 2 and recipient 2. Written addresses, unsupported destinations and radio model restrictions retain coverage.
- **Blocker.** Shipped rules accept “send mark one two to flight” as mark 12, but “send mark one to to flight” misses. The mark quantity parser still treats the first “to” after the first token as the separator even when the remaining destination fails and a later explicit separator completes the command. That leaves a numeric position without phonetic matching.
- **Checks and scope.** Audio-adapter verification passed format, lint, types, test collection and 834 targeted tests. No live simulator check was agreed. The inspected changes use bounded parsing with the existing digit resolver and change no trust boundary or roadmap milestone.
- **Next action.** Resolve the mark separator case and reverify before merging.
