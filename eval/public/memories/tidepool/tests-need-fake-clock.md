---
name: tests-need-fake-clock
description: Retry tests must use the fake_clock fixture
metadata:
  type: gotcha
source: tidepool-00 2026-04-16T09:00:00Z
---

Tests that touch retry must use the `fake_clock` fixture from tests/conftest.py. A real sleep makes tests/test_retry.py take 4 minutes.
