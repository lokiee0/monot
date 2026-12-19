---
name: ics-uid-is-booking-id
description: The calendar export uses the booking id as the event UID
metadata:
  type: decision
source: lanternfish-00 2026-04-22T09:00:00Z
---

Each event of the calendar export (.ics) uses the booking id as its UID, so a second export updates the event in the member's calendar and does not add another one.
