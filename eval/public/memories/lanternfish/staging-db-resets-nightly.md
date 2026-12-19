---
name: staging-db-resets-nightly
description: The staging database resets every night at 02:00
metadata:
  type: gotcha
source: lanternfish-00 2026-04-20T09:00:00Z
---

The staging database resets at 02:00 every night, so a test booking made late in the day is gone the next morning.
