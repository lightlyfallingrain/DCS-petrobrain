---
name: boundary-validation
description: Independently validate the receiver's value domain at process and language boundaries.
---

Type checks alone are insufficient. Validate finiteness before numeric conversion, bounds, enum membership, size and nested contents. Confirm encoder/decoder parity. Local peer processes may be independently restarted or version-skewed; test malformed and stale values without assuming upstream validation.
