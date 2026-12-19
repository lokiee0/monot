---
name: vat-follows-delivery-country
description: The VAT rate follows the delivery country for EU consumers
metadata:
  type: decision
source: quillcart-00 2026-04-10T09:00:00Z
---

VAT uses the delivery country, not the billing country, for consumers in the EU. `RateFor` in internal/tax/vat.go takes both and picks.
