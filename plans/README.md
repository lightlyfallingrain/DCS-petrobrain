# Active plans

A plan is a decision and execution aid, not a transcript. Read the relevant ROADMAP entry first.

- `plan.md`: goal, scope/non-scope, design/interfaces, stages, verification and consequential risks. Number user decisions **U1**, **U2**… under `Decisions Requiring User Input`; retain the **Answered** marker and implementation coverage.
- `alignment.md`: verdict, expectations, unresolved concerns.
- `implementation.md`: U-ID coverage, material deviations, tests and limits.
- `review.md`, `risk-review.md`, `dod-check.md`: current verdict, outstanding findings and evidence; resolve in place.
- Use the existing role file for each verdict, including `plan.md` for the architect. For roles without a listed file use `<role>.md`. Follow the staging and commit rules in AGENTS.md.
- Replace stale content. No transcripts, duplicate summaries, file-by-file chronicles or repeated approval narratives. Put durable contracts in their owning code/docs.
- After merge, close the roadmap entry. Remove finished plans when no active work depends on them; use Git for historical retrieval. Don't delete unmerged or shared plans.

## Budgets (words per file)

| Plan | Alignment / implementation / reviews / explore notes | Other plan notes |
|---:|---:|---:|
| 1500 | 500 | 800 |

Aim well below these. Existing oversized files may shrink without losing decisions. If indispensable information exceeds the limit, obtain explicit user approval and record `Budget exception (user approved): <specific reason>` in the first 12 lines. Never split prose to evade a budget.

## History

Historical plan files (including the old archive) are recoverable from `93de149e0dbeea7d79f38ba998471a27d32f588c` or the original baseline in `docs/LEAN_REFERENCE.md`. Example:

```sh
git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/<directory>/plan.md
```

Archived path references in older records refer to Git history, not missing requirements. Use current code and active roadmap before reusing them. BL-16 / BL-B154 legacy plans now contain history pointers; BL-17 and BR-2 require fresh scope alignment before resumption.
