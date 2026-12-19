---
name: docker-memory-limit
description: Docker builds die with exit code 137 above 4 GB on this laptop
metadata:
  type: gotcha
source: quillcart-00 2026-04-08T09:00:00Z
---

Docker on this laptop has 4 GB of memory. A build that needs more dies with exit code 137 and no message.
