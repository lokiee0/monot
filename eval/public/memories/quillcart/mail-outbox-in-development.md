---
name: mail-outbox-in-development
description: In development mail goes to an outbox folder and is not sent
metadata:
  type: gotcha
source: quillcart-00 2026-04-15T09:00:00Z
---

In development `Send` in internal/mail/send.go writes each mail to the outbox folder and sends nothing. Only the server runs with QUILLCART_MAIL set to live.
