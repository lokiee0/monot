---
name: release-version-two-files
description: The version must match in pyproject.toml and the package
metadata:
  type: gotcha
source: tidepool-00 2026-04-17T09:00:00Z
---

The version lives in two places, pyproject.toml and src/tidepool/__init__.py. The release check fails when they differ.
