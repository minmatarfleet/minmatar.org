---
id: meta/hooks/hook-skill-or-check
title: Choose how a learning is enforced
domain: meta
origin: experience
sources: []
enforce: skill
skills: [meta-digesting-sources, meta-authoring-skills]
hooks: []
updated: 2026-11-28
---

# Choose how a learning is enforced

> **Rule:** Mark each learning with the enforcement it needs: hook (must happen every time at an agent event, mechanically checkable), check (lint or CI can verify it), skill (needs judgment), or none (background knowledge).

There are several ways to make an agent follow a rule, and they differ in strength and cost. Skills are guidance, and agents sometimes skip them. Hooks run every time on events like "after a file edit", but they're blunt and configured differently on every platform. Lint and CI checks verify after the fact.

Picking the lightest mechanism that reliably works keeps hooks few and skills focused.

## Why it works

Matching the mechanism to the rule avoids two failure modes: important invariants left to an agent's judgment, and judgment calls turned into rigid scripts that block legitimate work.

## When it doesn't apply

Creative domains (writing, images) rarely have mechanically checkable rules, so default those to skill.

## Example

"Never commit secrets" becomes a hook (before a commit or shell call) plus a check (a CI scan). "Run the formatter after edits" becomes a hook (after a file edit). "Name things by intent" stays a skill.

## Go deeper

- Generalized from building this library.

## Related

- [Atomic learnings compose into task-sized skills](../skills/learnings-are-not-skills.md)
