---
name: extract-feature-diff
description: Inspect actual source changes against the experimental integration baseline.
---

From the feature worktree, verify HEAD and inspect the complete changed-path list:

```bash
git diff --stat experiment/lean-agents...HEAD
git diff --name-only experiment/lean-agents...HEAD
git diff experiment/lean-agents...HEAD
```

Limit subsequent reads to relevant files, but include configuration, tests and interfaces where they affect the finding. Do not review a subset as if it were the entire diff. On the integration branch, specify a meaningful earlier revision.
