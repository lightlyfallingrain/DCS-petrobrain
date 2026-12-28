# Firing backlog definition of done

- Role: DoD
- Verdict: FAILED
- Tested revision: `b17a95642f76b8832d6412c11399a14f498c8394`
- Evidence: Baseline diff check passed. All local Markdown links and roadmap references resolve. AC-B25, BL-B185 and WB-B10 each have one open index entry. WB-B6 records evasion and simulator countermeasures, and WB-B7 points to the follow-on behavior. Targetless launch handling is explicitly open in AC-B25.
- Finding: The classification order assigns fire on a Cover Me recipient in the same flight to `incoming-fire-flight`. WB-B10 describes the Cover Me response under `incoming-fire-escort` only. Capture the overlap as an open design question before closing backlog capture.
- Verification limits: Documentation only. Runtime suites and live DCS checks did not apply.
- Next action: Record the overlap in WB-B10 and recheck the revised documentation.
