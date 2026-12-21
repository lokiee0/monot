---
name: invoice-numbers-gapless
description: Invoice numbers have no gaps; the number is taken in the saving transaction
metadata:
  type: decision
source: quillcart-00 2026-04-09T09:00:00Z
---

Invoice numbers must have no gaps: `NextNumber` in internal/invoice/number.go takes the number inside the same transaction that saves the invoice. The tax office rejects a year with a missing number.
