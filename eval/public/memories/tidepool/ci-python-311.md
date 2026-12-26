---
name: ci-python-311
description: CI runs Python 3.11 (also names: pyproject.toml, .github/workflows/ci.yml)
metadata:
  type: gotcha
source: tidepool-00 2026-05-17T09:00:00Z
---

CI runs Python 3.11 and this laptop has 3.12. Syntax that only 3.12 has, such as a `type` alias statement, passes here and fails in .github/workflows/ci.yml.
