---
name: migrations-before-code
description: TID-158: the deploy runs migrations/ before the new code starts (also names: deploy/release.sh)
metadata:
  type: gotcha
source: tidepool-00 2026-05-17T09:00:00Z
---

deploy/release.sh runs every new file in migrations/ while the old code is still serving. A renamed or dropped column breaks the old code, so do it in two releases: add and copy first, drop in the next one. Found in TID-158.
