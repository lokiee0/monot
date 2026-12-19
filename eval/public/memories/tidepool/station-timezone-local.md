---
name: station-timezone-local
description: Station timestamps are local time; convert them with the tz column
metadata:
  type: gotcha
source: tidepool-00 2026-04-14T09:00:00Z
---

Station timestamps arrive in local time without an offset. Convert them with the station's `tz` column from migrations/0007_station_timezone.sql before storing. Storing them as UTC shifted the tide tables by one hour in TID-131.
