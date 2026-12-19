---
name: payment-webhook-idempotent
description: The payment webhook is idempotent on the event id
metadata:
  type: decision
source: lanternfish-00 2026-04-10T09:00:00Z
---

The payment webhook stores each event id in `processed_events` and answers 200 for a repeat. The provider retries for 3 days, so it must never answer 500 for an event it already knows.
