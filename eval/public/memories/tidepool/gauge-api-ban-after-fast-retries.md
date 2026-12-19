---
name: gauge-api-ban-after-fast-retries
description: The gauge API bans a client after 5 requests in 10 seconds
metadata:
  type: gotcha
source: tidepool-00 2026-04-10T09:00:00Z
---

The gauge API bans a client for 1 hour after 5 requests inside 10 seconds, so the poller's retry delay starts at 4 seconds and never goes below it.
