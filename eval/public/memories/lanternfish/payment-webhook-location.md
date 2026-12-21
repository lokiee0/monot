---
name: payment-webhook-location
description: Where the payment webhook handler lives
metadata:
  type: pointer
source: lanternfish-00 2026-04-10T09:00:00Z
---

The payment webhook handler is `handlePaymentWebhook` in app/api/webhooks/payment.ts. The signature check is in the same file.
