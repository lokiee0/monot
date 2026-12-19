---
name: sqlite-one-writer
description: The SQLite store has one writer connection
metadata:
  type: gotcha
source: quillcart-00 2026-04-10T09:00:00Z
---

The SQLite store runs in WAL mode with one writer connection. A second writer gets `database is locked` while the nightly export runs. Use the writer from `Open` and never open another one.
