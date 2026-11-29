---
id: meta/skills/flat-skill-folders
title: Keep skill folders flat and group them by name prefix
domain: meta
origin: source
sources: [agentskills-spec]
enforce: check
skills: [meta-authoring-skills]
hooks: []
updated: 2026-11-28
---

# Keep skill folders flat and group them by name prefix

> **Rule:** Put every skill directly under the skills folder, and show its group with a name prefix (coding-…, design-…) rather than nested folders.

Some platforms only discover skills one folder deep. A neat folder tree (skills/coding/testing/SKILL.md) works in one tool and silently disappears in another. A name prefix gives the same grouping and sorting while staying visible everywhere.

## Why it works

Portability across platforms is the point of this library. The lowest common denominator for discovery is a flat folder, and prefixes cost nothing.

## When it doesn't apply

Material agents don't discover directly (learnings, sources, hooks) can be nested freely.

## Example

skills/coding-error-handling/SKILL.md works everywhere. skills/coding/error-handling/SKILL.md is invisible to some platforms.

## Go deeper

- [Agent Skills specification digest](../../../sources/agentskills-spec.md): Gemini CLI discovery rules.

## Related

- [The description is the trigger](description-is-the-trigger.md)
