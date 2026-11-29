---
id: meta/skills/learnings-are-not-skills
title: Atomic learnings compose into task-sized skills
domain: meta
origin: experience
sources: []
enforce: skill
skills: [meta-authoring-skills, meta-digesting-sources]
hooks: []
updated: 2026-11-28
---

# Atomic learnings compose into task-sized skills

> **Rule:** Capture knowledge as atomic learnings (one rule each), but ship it to agents as a few task-sized skills that each synthesize many learnings; never one skill per learning.

Atomic notes are the right unit for *writing and checking* knowledge: one idea, easy to trace to its source, easy to merge or correct. They are the wrong unit for *using* knowledge: every skill's description sits in the agent's context permanently, and hundreds of tiny skills would crowd it, conflict with each other, and strip each rule of the guidance that makes it usable.

So the library has two layers: learnings for people and for traceability, and skills for agents, each a coherent workflow built from several learnings.

## Why it works

It keeps the agent's decision simple (a handful of clear choices), lets each skill resolve conflicts and order its rules, and still preserves every rule's reasoning in the bundled learnings.

## When it doesn't apply

A learning that stands alone as a complete task procedure can be the only learning a skill cites.

## Example

Three learnings (fail fast at boundaries, never swallow exceptions silently, write actionable messages) compose into one coding-error-handling skill, not three skills.

## Go deeper

- Generalized from building this library.

## Related

- [Choose how a learning is enforced](../hooks/hook-skill-or-check.md)
- [Load detail only when it is needed](progressive-disclosure.md)
