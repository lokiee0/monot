---
name: station-12-sensor-offset
description: Station 12 reads 3 cm too high since its sensor swap
metadata:
  type: gotcha
source: tidepool-00 2026-04-23T09:00:00Z
---

Station 12 reports 3 cm too high since its sensor swap. The offset is applied in `apply_offsets` in src/tidepool/store.py, not in the poller.
