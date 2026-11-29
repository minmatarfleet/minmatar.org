---
id: meta/skills/progressive-disclosure
title: Load detail only when it is needed
domain: meta
origin: source
sources: [agentskills-spec]
enforce: check
skills: [meta-authoring-skills]
hooks: []
updated: 2026-11-28
---

# Load detail only when it is needed

> **Rule:** Keep SKILL.md short (under about 500 lines), move long examples, tables and edge cases into references/, and link each file with the situation in which to open it.

Skills load in stages: the metadata always, the body when the skill is triggered, and reference files only when the body points to them and the task needs them. This is called **progressive disclosure**, and it lets a skill hold a lot of knowledge while costing little context until it's used.

## Why it works

Context is shared with the actual task. A short body leaves room for the code, documents and conversation the agent is working on, and on-demand references mean depth is available without being paid for up front.

## When it doesn't apply

A small skill that fits comfortably in one file doesn't need a references folder.

## Example

In SKILL.md, a line such as `- [Migration edge cases](references/migrations.md): open it when a schema change drops a column.` The edge cases cost nothing until that situation comes up.

## Go deeper

- [Agent Skills specification digest](../../../sources/agentskills-spec.md): progressive disclosure.

## Related

- [The description is the trigger](description-is-the-trigger.md)
- [Atomic learnings compose into task-sized skills](learnings-are-not-skills.md)
