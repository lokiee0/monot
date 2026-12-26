---
name: image-build-needs-cgo
description: QC-137: the server image needs CGO_ENABLED=1 for SQLite (also names: Dockerfile, Makefile)
metadata:
  type: gotcha
source: quillcart-00 2026-05-17T09:00:00Z
---

The SQLite driver needs cgo. An image built with `CGO_ENABLED=0` builds without an error and stops at start with "binary was compiled without cgo". Keep it set in Dockerfile and Makefile (QC-137).
