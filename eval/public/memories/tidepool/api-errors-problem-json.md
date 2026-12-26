---
name: api-errors-problem-json
description: API errors are problem+json with a code field (also names: src/tidepool/api.py, PR #224)
metadata:
  type: decision
source: tidepool-00 2026-05-17T09:00:00Z
---

Every error of the HTTP API is `application/problem+json` with a stable `code` field such as `station_unknown`. The harbour dashboard matches on `code`, not on the text or the status alone. Set in PR #224.
