---
name: slots-computed-in-utc
description: Slots are computed in UTC; pass the zone to the calendar
metadata:
  type: gotcha
source: lanternfish-00 2026-04-09T09:00:00Z
---

`availableSlots` in app/booking/slots.ts computes in UTC and the calendar renders in the gym's zone. A class at 23:30 shows on the next day unless `zone` is passed through.
