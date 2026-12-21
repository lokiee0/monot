---
name: backfill-script-location
description: Where the backfill lives: scripts/backfill.py
metadata:
  type: pointer
source: tidepool-00 2026-04-15T09:00:00Z
---

The backfill lives in scripts/backfill.py, function `backfill_range`. It calls the same `poll_station` as the poller in src/tidepool/poller.py.
