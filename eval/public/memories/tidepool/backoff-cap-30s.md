---
name: backoff-cap-30s
description: Retry backoff is capped at 30 seconds since TID-118
metadata:
  type: decision
source: tidepool-00 2026-04-10T09:00:00Z
---

Retry backoff in src/tidepool/retry.py is capped at 30 seconds (`MAX_BACKOFF_SECONDS`). A longer cap made the hourly summary miss readings in TID-118.
