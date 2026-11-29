---
id: design/forms/validate-after-field
title: Validate each field after it's completed
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-forms, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Validate each field after it's completed

> **Rule:** Check a field's input when the person leaves it (on blur), not on every keystroke and not only when the form is submitted.

Luke Wroblewski popularized a 2009 study (with the firm Etre) comparing validation styles. The best inline-validation version produced more successful completions, fewer errors and faster completion than validating on submit. Validating *while people were still typing* did worse than validating after they finished a field: it flags "invalid email" before they've finished typing it.

## Why it works

On-blur validation catches the error while the field is still in mind, and close to where it happened. Submit-time validation sends people hunting back through the form. Keystroke validation scolds them in the middle of a thought.

## When it doesn't apply

It was a small study (22 participants), so trust the direction more than the exact percentages. Fields where live feedback helps (a password strength meter, a username availability check) can give positive guidance as people type, but shouldn't show errors until the field is complete.

## Example

Typing "ana@exam" shows nothing. Tabbing out of the field shows "That email looks incomplete. Check the part after @" right under the field. Fixing it clears the message immediately.

Enforce it in code: the shared input component validates on blur by default, so features don't each choose.

## Go deeper

- Original idea: Luke Wroblewski, *Web Form Design*; the Etre inline-validation study (2009).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 9.

## Related

- [Build UX rules into shared components](../../coding/frontend/ux-rules-in-components.md)
- [Prefer constraints to error messages](../interaction/constraints-over-errors.md)
