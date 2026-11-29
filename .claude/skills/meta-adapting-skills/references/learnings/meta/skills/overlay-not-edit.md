---
id: meta/skills/overlay-not-edit
title: Adapt base skills through overlays, not edits
domain: meta
origin: experience
sources: []
enforce: check
skills: [meta-adapting-skills]
hooks: []
updated: 2026-11-28
---

# Adapt base skills through overlays, not edits

> **Rule:** In a project that installs base skills, write its own rules in the skill's PROJECT.md, and never edit the installed base files.

Base skills are generic. Each project has its own conventions, stack and history. If a project edits the installed SKILL.md directly, every future library update either overwrites those edits or is blocked by them. A separate PROJECT.md overlay, which the base skill tells the agent to read first, keeps the two apart.

## Why it works

The base can be updated freely while the project's own knowledge survives, and the overlay shows exactly how this project differs from the general standard.

## When it doesn't apply

When a base rule is wrong *everywhere*, fix it in the library and reinstall, instead of overriding it in every project.

## Example

In a project's .agents/skills/coding-testing/ folder, SKILL.md is the base (replaced on update), and PROJECT.md says "this repo uses table-driven tests in tests/unit/".

## Go deeper

- Generalized from building this library.

## Related

- [Generalize lessons from private work before publishing](../privacy/generalize-before-publishing.md)
