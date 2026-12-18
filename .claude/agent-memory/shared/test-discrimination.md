---
name: test-discrimination
description: A passing negative or guard test may prove nothing unless it can fail.
---

Remove or perturb the mechanism being tested and confirm the test fails for the expected reason. For grouped guards, exercise each independent case. Recheck discriminating power when downstream consumers change; a redundant guard can make an old test tautological. Use actual producer/consumer interfaces.
