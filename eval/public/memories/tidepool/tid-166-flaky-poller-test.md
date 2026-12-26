---
name: tid-166-flaky-poller-test
description: TID-166: tests/test_poller.py fails about one run in ten on CI
metadata:
  type: state
source: tidepool-00 2026-05-17T09:00:00Z
---

TID-166: `test_poll_all_stations` in tests/test_poller.py fails about one run in ten, on main too, because it depends on the order of a set. A red run of that one test is not caused by your change. The fix waits in PR #221.
