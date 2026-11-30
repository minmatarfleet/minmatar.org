---
id: meta/privacy/private-terms-stay-local
title: Keep the list of private terms out of the public repo
domain: meta
origin: experience
sources: []
enforce: check
skills: [meta-generalizing-learnings]
hooks: []
updated: 2026-11-28
---

# Keep the list of private terms out of the public repo

> **Rule:** Keep the names to block (organizations, products, codenames, people, internal hosts) in a git-ignored file on your own machine, and have the validator scan for them.

An automated scan is the best safety net against leaking private names. But a list of private names, committed to a public repo, would publish exactly what it's meant to protect. So the list lives outside git, and the scanner reads it locally.

## Why it works

The local list still lets the validator and the pre-commit hook catch leaks automatically on your machine, where commits are made. Generic patterns (emails, private IPs, tokens) contain no private names, so they can safely live in the public validator and run in CI.

## When it doesn't apply

Shared team libraries may need a shared denylist. Keep it in a private store or secret, never in the public repo.

## Example

~/.config/skills-library/private-terms: one term per line, never committed, read by `python3 scripts/skills.py validate`.

## Go deeper

- Generalized from building this library.

## Related

- [Generalize lessons from private work before publishing](generalize-before-publishing.md)
