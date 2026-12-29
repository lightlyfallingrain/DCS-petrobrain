# Definition of done

- **Role and verdict.** Independent DoD, light workflow, PASSED at `b62d546ff522356fc0678e74d637301dac17f73c`.
- **Acceptance.** Shipped rules confirm “Dragonfly one to status”, “Dragonfly won to status” and “Dragonfly1 to status” reach wingman 2. “Send mark five to Dragonfly one to” selects Dragonfly 12, “send mark one to to flight” selects mark 12 and flight, and “send mark one to to” retains mark 1 and recipient 2. “Send mark to flight” still requires its missing value or separator. Coverage includes spoken radio model digits and written callsigns.
- **Checks and scope.** Audio-adapter verification passed format, lint, types, test collection and 836 targeted tests. Separator lookahead is limited to the four-token quantity grammar and requires a complete recipient. The existing digit resolver and validation remain authoritative. No trust boundary or roadmap milestone changes. Verification used transcripts and test doubles.
- **Next action.** Integrate the reviewed change into main after checking the integration checkout.
