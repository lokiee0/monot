---
name: summary-rounds-delay-up
description: PR #216: the summary job rounds the retry delay up to a whole second (also names: src/tidepool/summary.py, tests/test_summary.py)
metadata:
  type: decision
source: tidepool-00 2026-05-17T09:00:00Z
---

`backoff_delay` returns a float since TID-142. The summary job needs whole seconds, so src/tidepool/summary.py rounds the delay up with `math.ceil` (PR #216). Rounding down broke the 4 second floor.
