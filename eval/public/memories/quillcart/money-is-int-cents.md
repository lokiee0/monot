---
name: money-is-int-cents
description: QC-130: money is int64 cents, printed with money.Format (also names: internal/money, PR #70)
metadata:
  type: decision
source: quillcart-00 2026-05-17T09:00:00Z
---

Amounts are int64 cents everywhere. Print one with `money.Format` from internal/money, never with a float: `float64(c)/100` gave 0.01 differences in the accountant's import (QC-130, PR #70).
