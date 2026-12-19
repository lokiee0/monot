---
name: gh-two-accounts
description: Check `gh auth status` before `gh pr create`: this laptop has two accounts
metadata:
  type: gotcha
source: lanternfish-00 2026-04-06T09:00:00Z
---

This laptop is signed in to `gh` with two accounts. Run `gh auth status` before `gh pr create`, because a PR opened from the wrong account cannot be moved.
