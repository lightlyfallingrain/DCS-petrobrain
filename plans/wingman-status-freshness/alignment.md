# Wingman status freshness

## Goal check

Goal Aligner reviewed 0e7cbbf758e83a9e53a6208a30f11125d3579ab9. **ALIGNED**.

- **E1, pilot report and WB-13.** A fresh observation for the addressed wingman in this mission should produce its available weapons, fuel and damage information. The sortie evidence shows fresh collector data during the investigation. The sample used at command receipt remains unknown.
- **E2, inferred from WB-13.** Clock differences in either direction between hosts should have no effect on freshness. The collector’s unit velocity receiver stamps its own wall time. WingbrainManager.status_fields subtracts that stamp from body-layer wall time, so clock skew can reject fresh data or accept stale data. This defect is reproducible in principle. Its role in the sortie is unconfirmed.
- **E3, existing safety of reports.** Preserve the configured age limit, mission sequence, current member identity and missing-field fallback. Repeatedly reading a frozen cache must still let the observation expire. Check recovery once fresh observations resume.
- **E4, existing WB-14.** Apply the same freshness judgement to automatic bingo and weapons exhaustion observations. The crew poll passes status_fields to automatic_status.observe. Verify stale samples cannot create transitions and fresh ones work across host clock differences.

No unresolved player decision. Next, the architect should cover age at command receipt, delayed responses and startup against a stale cache.
