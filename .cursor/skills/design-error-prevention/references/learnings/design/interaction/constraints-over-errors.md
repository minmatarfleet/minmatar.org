---
id: design/interaction/constraints-over-errors
title: Prefer constraints to error messages
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-error-prevention]
hooks: []
updated: 2026-11-28
---

# Prefer constraints to error messages

> **Rule:** Where an input or action can be invalid, make the invalid option impossible to choose, rather than accepting it and reporting an error afterwards.

Norman's **constraints** make wrong actions impossible instead of punishable. A date picker that blocks past dates can't produce a "date must be in the future" error. An amount field that caps at the available balance can't overdraw.

When something is unavailable for a reason, show the reason next to the disabled control, so the constraint doesn't feel arbitrary.

## Why it works

An error message is a correction after the fact: it costs a round trip and some goodwill. A constraint costs nothing, because the mistake can't happen.

## When it doesn't apply

Don't silently constrain things people legitimately need. A disabled button with no explanation is its own usability bug. Server-side validation is still required, because constraints in the interface are a convenience, not security.

## Example

A "Book" button stays disabled until a time slot is selected, with the hint "Pick a time to continue". The slot picker only shows times that are actually available, so "that slot is taken" errors can't occur.

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (constraints).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 7.

## Related

- [Prevent, then undo, then confirm](../errors/prevent-undo-confirm.md)
- [Validate each field after it's completed](../forms/validate-after-field.md)
