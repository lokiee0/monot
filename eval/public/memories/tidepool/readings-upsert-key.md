---
name: readings-upsert-key
description: Readings are upserted on station and measured time
metadata:
  type: decision
source: tidepool-00 2026-04-11T09:00:00Z
---

Readings are upserted on (station_id, measured_at). Do not add `source` to the key: two feeds report the same reading and it must stay one row.
