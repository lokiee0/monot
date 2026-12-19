---
name: pdf-font-embedded
description: The invoice PDF must embed its font (QC-61)
metadata:
  type: gotcha
source: quillcart-00 2026-04-13T09:00:00Z
---

The invoice PDF embeds its font from assets/fonts. The print shop's machine has no system fonts and printed boxes in place of letters in QC-61.
