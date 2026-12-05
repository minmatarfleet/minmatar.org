---
id: design/forms/every-field-is-a-cost
title: Every form field is a cost; never ask for what you already know
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-forms]
hooks: []
updated: 2026-11-28
---

# Every form field is a cost; never ask for what you already know

> **Rule:** Justify each field by who uses the data and what breaks without it; delete or defer the rest, and pre-fill anything the system already knows.

Forms are where a product asks something of people, and every field adds effort, a chance to make an error, and a chance to give up. The most common waste is asking for information the system already has: data from a previous step, a connected account, an import, or the user's organization.

Ask only for what you can't get elsewhere, and ask for optional profile information *after* people have reached their first success, explaining why you want it.

## Why it works

Shorter forms complete more often. Baymard Institute's checkout research consistently finds "too long or complicated" among the top reasons people abandon. Pre-filled answers are also more accurate than retyped ones.

## When it doesn't apply

Some fields are legally required, or needed to prevent fraud. Keep them, and explain why (see [explain why you ask](explain-why-you-ask.md)).

## Example

A sign-up form asks for name, email, company size, phone and job title before the user has seen anything. The revised version asks for email and password only. Company size and role are asked later, on a screen that says "Tell us about your team so we can suggest a setup".

Exercise: for each field, write who uses the data and what breaks without it. If nobody can answer, remove the field.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (reservoir of goodwill); Luke Wroblewski, *Web Form Design*; Baymard Institute checkout research.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 9.

## Related

- [Protect the reservoir of goodwill](reservoir-of-goodwill.md)
- [Don't force account creation before value](no-forced-accounts.md)
