---
name: email-templates-plain-text
description: Every email template needs a plain-text body too
metadata:
  type: decision
source: lanternfish-00 2026-04-14T09:00:00Z
---

Every email template in lib/email/templates.ts ships an HTML body and a plain-text body. The gym's own mail client shows plain text only.
