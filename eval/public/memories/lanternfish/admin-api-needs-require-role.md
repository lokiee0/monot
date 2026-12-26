---
name: admin-api-needs-require-role
description: LAN-104: API routes under app/api/admin/ check the role themselves (also names: lib/auth/require-role.ts)
metadata:
  type: decision
source: lanternfish-00 2026-05-17T09:00:00Z
---

middleware.ts protects the admin pages but its matcher leaves out /api. Each route under app/api/admin/ must call `requireRole` from lib/auth/require-role.ts itself. One route was public for a week in LAN-104.
