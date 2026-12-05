---
id: meta/skills/description-is-the-trigger
title: The description is the trigger
domain: meta
origin: source
sources: [agentskills-spec]
enforce: check
skills: [meta-authoring-skills]
hooks: []
updated: 2026-11-28
---

# The description is the trigger

> **Rule:** Write every skill description as what it does plus "Use when ..." with concrete tasks, file types and phrases, in under 1024 characters.

Agents don't read every skill. At startup they see only each skill's name and description, and decide from those alone whether to load the full instructions. The description is therefore the skill's only chance to be picked for the right task, and skipped for the wrong one.

## Why it works

A vague description ("Helps with tests") either never matches or matches everything. Concrete triggers (the tasks, file types and phrases a user would actually say) match the agent's decision process.

## When it doesn't apply

Never skip it. A skill the user only invokes by name still needs a description, so it shows up in listings.

## Example

**Weak:** "Helps with tests."

**Strong:** "Write and review automated tests using arrange-act-assert and one behavior per test. Use when adding tests, fixing flaky tests, or reviewing changes to test files."

## Go deeper

- [Agent Skills specification digest](../../../sources/agentskills-spec.md): frontmatter and progressive disclosure.

## Related

- [Load detail only when it is needed](progressive-disclosure.md)
