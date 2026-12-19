---
name: tid-142-full-jitter
description: TID-142: the retry delay uses full jitter with a floor of 4 seconds
metadata:
  type: decision
source: tidepool-01 2026-05-04T10:30:00Z
---

TID-142: retry delays use full jitter, a random delay between 4 seconds and the backoff value. Equal jitter was tried first and two pollers still collided.
