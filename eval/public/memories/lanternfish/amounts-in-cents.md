---
name: amounts-in-cents
description: PR #340: money is stored in cents (also names: app/admin/actions/refund.ts, lib/payments/provider.ts)
metadata:
  type: decision
source: lanternfish-00 2026-05-17T09:00:00Z
---

Since PR #340 `booking.amount` and every amount passed to lib/payments/provider.ts are integer cents. Old rows were migrated. A rule written as "over 50 euros" compares with 5000.
