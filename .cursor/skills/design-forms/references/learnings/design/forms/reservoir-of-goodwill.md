---
id: design/forms/reservoir-of-goodwill
title: Protect the reservoir of goodwill
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-forms]
hooks: []
updated: 2026-11-28
---

# Protect the reservoir of goodwill

> **Rule:** Treat user goodwill as a finite reservoir: avoid the things that drain it (hidden information, punishing people for doing things their way, unnecessary questions, fake sincerity, obstacles) and do the things that refill it.

Krug's most humane idea: everyone arrives with a reservoir of goodwill toward your product. Each problem drains it a little. It can be refilled, but one bad enough experience can empty it at once, and then people leave or arrive at support already angry.

**What drains it:** hiding what people want to know (prices, contact details), punishing them for not doing things your way, asking for information you don't need, fake sincerity, flashy obstacles between them and the task, and looking amateurish.

**What refills it:** making the main things obvious, telling people what they want to know up front, saving them steps, anticipating questions, helping them recover from errors, and apologizing when you can't help.

## Why it works

The reservoir explains why small annoyances matter. They accumulate, and the user who hits a real problem after five small ones is far less forgiving than one who hits it fresh.

## When it doesn't apply

This is a lens for prioritizing, not a rule you can check. Pair it with the specific learnings (field costs, formatting tolerance, error messages) that turn it into concrete changes.

## Example

A pricing page that hides prices behind "Contact sales" drains goodwill. One that shows prices, explains what's included, and offers "Talk to us" for custom needs fills it, even for visitors who end up contacting sales anyway.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (the reservoir of goodwill).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 9.

## Related

- [Every form field is a cost; never ask for what you already know](every-field-is-a-cost.md)
- [Accept any reasonable formatting](accept-any-formatting.md)
- [Error messages say what went wrong and how to fix it](../copy/actionable-error-messages.md)
