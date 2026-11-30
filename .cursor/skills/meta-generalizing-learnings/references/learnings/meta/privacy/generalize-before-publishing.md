---
id: meta/privacy/generalize-before-publishing
title: Generalize lessons from private work before publishing
domain: meta
origin: experience
sources: []
enforce: check
skills: [meta-generalizing-learnings]
hooks: []
updated: 2026-11-28
---

# Generalize lessons from private work before publishing

> **Rule:** Before a lesson from a job, client or private project enters a public library, restate it as a principle that holds in unrelated contexts, removing every name, path, number, story detail and code fragment that could identify its origin.

Some of the most valuable lessons come from real work, and real work is usually confidential. A public repository is permanent and searchable, and git history keeps text even after it's deleted. The lesson is worth sharing. The context it came from isn't.

Generalizing usually *improves* the lesson: stripped of one company's specifics, it becomes a principle that applies anywhere.

## Why it works

Identifying details can breach confidentiality and reveal internal systems, and they add nothing to a general principle. A niche combination of details (an unusual industry, a specific stack and a specific incident) can identify an organization even without names.

## When it doesn't apply

If a lesson only makes sense with the private context, it isn't general. Keep it in that project's own PROJECT.md or AGENTS.md.

## Example

**Before:** "Our nightly sync job at <company> double-charged users because the retry hit /v2/charge without an idempotency key."

**After:** "Make every retried side-effecting call idempotent (send an idempotency key) so that retries can't duplicate the effect."

## Go deeper

- Generalized from building this library.

## Related

- [Keep the list of private terms out of the public repo](private-terms-stay-local.md)
- [Adapt base skills through overlays, not edits](../skills/overlay-not-edit.md)
