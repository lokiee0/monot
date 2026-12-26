---
name: cron-runs-in-utc
description: LAN-112: cron schedules in vercel.json are UTC (also names: app/api/cron/)
metadata:
  type: gotcha
source: lanternfish-00 2026-05-17T09:00:00Z
---

The routes under app/api/cron/ are started by the schedule in vercel.json, which is UTC. The gym is in Europe/Lisbon, so a job for 08:00 local needs 07:00 UTC in summer and 08:00 UTC in winter. The route has to check the local hour itself (LAN-112).
