---
name: golden-pdf-files
description: PR #66: PDF layout changes need new golden files (also names: internal/invoice/testdata/)
metadata:
  type: gotcha
source: quillcart-00 2026-05-17T09:00:00Z
---

The tests of internal/invoice compare each PDF with a file in internal/invoice/testdata/. After a wanted layout change run `go test ./internal/invoice -update` and look at the new files before you commit them (PR #66).
