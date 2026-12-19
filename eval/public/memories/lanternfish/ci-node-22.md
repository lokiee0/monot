---
name: ci-node-22
description: CI needs Node 22
metadata:
  type: gotcha
source: lanternfish-00 2026-04-21T09:00:00Z
---

CI runs Node 22. The lockfile breaks on Node 20 because of an optional dependency of the image resizer.
