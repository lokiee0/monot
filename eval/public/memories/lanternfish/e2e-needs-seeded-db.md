---
name: e2e-needs-seeded-db
description: Run db:seed before the e2e suite
metadata:
  type: gotcha
source: lanternfish-00 2026-04-13T09:00:00Z
---

The e2e suite in e2e/booking.spec.ts needs `npm run db:seed` first. Without it every test fails on the login step with a timeout, not with a clear error.
