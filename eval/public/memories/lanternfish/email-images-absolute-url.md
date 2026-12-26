---
name: email-images-absolute-url
description: PR #342: images in emails need an absolute URL from APP_URL (also names: lib/email/templates.ts)
metadata:
  type: gotcha
source: lanternfish-00 2026-05-17T09:00:00Z
---

An image in an email needs a full URL built from `APP_URL`. A relative /public path renders on the preview page and shows a broken image in the member's inbox (PR #342).
