---
id: design/forms/accept-any-formatting
title: Accept any reasonable formatting
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-forms, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Accept any reasonable formatting

> **Rule:** Accept phone, card, account and similar numbers with or without spaces, dashes and other separators, and normalize them in code instead of rejecting them.

Krug lists "punishing me for not doing things your way" among the fastest ways to drain the user's goodwill. Rejecting "555-123-4567" because the system wants "5551234567" is the purest example: the computer could fix it trivially, and instead asks the human to.

## Why it works

People type numbers the way they see them printed: in groups, with separators. Normalizing is a few lines of code. Rejecting costs a failed submission, confusion, and a little resentment every time.

## When it doesn't apply

When formatting carries meaning (case-sensitive codes, leading zeros, letters that look like digits), normalize carefully and show the normalized value back so people can check it.

## Example

A card number field accepts "4242 4242 4242 4242", "4242-4242-4242-4242" or "4242424242424242", strips the separators, and displays it grouped in fours. The hint text says "Spaces are fine".

Enforce it in code: the shared input component normalizes known formats, so individual forms can't forget.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (reservoir of goodwill).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 9.

## Related

- [Protect the reservoir of goodwill](reservoir-of-goodwill.md)
- [Build UX rules into shared components](../../coding/frontend/ux-rules-in-components.md)
