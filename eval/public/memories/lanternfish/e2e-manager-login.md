---
name: e2e-manager-login
description: PR #331: the e2e suite logs in as staff; use loginAs for a manager (also names: e2e/helpers.ts)
metadata:
  type: gotcha
source: lanternfish-00 2026-05-17T09:00:00Z
---

The e2e suite signs in as a staff user by default. A test of something only a manager sees calls `loginAs("manager")` from e2e/helpers.ts first, or the button is not there and the test times out (PR #331).
