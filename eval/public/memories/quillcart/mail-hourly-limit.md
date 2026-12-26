---
name: mail-hourly-limit
description: QC-134: the mail provider allows 100 mails an hour for now
metadata:
  type: state
source: quillcart-00 2026-05-17T09:00:00Z
---

QC-134: until the shop's domain is verified, the mail provider takes 100 mails an hour and drops the rest without an error. A job that sends more has to spread them over hours.
