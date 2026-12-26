---
name: refund-sandbox-down
description: LAN-115: the payment provider's sandbox rejects refunds (also names: lib/payments/fake.ts)
metadata:
  type: state
source: lanternfish-00 2026-05-17T09:00:00Z
---

LAN-115: the provider's sandbox answers every refund with `invalid_request` since May 15, and their support has a ticket. Test refunds against the fake in lib/payments/fake.ts with `PAYMENTS=fake`.
