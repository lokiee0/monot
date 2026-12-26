---
name: gauge-code-mapping
description: PR #219: the gauge feed sends gauge codes, not station ids (also names: src/tidepool/stations.py)
metadata:
  type: gotcha
source: tidepool-00 2026-05-17T09:00:00Z
---

The gauge feed names a reading by its gauge code. `station_for` in src/tidepool/stations.py maps the code to a station id, and a reading with an unknown code is dropped without a log line. A replaced gauge has a new code that has to be added there (PR #219).
