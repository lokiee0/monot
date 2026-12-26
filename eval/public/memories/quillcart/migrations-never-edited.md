---
name: migrations-never-edited
description: PR #68: an applied file in internal/store/migrations/ is never edited
metadata:
  type: gotcha
source: quillcart-00 2026-05-17T09:00:00Z
---

The files in internal/store/migrations/ are embedded in the binary and run at start by number. The server records only the number, so an edit of an applied file is silently skipped there. Add a new file (PR #68).
