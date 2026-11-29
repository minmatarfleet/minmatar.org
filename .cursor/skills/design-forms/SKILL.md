---
name: design-forms
description: Design and review forms, sign-up, checkout and onboarding flows so they ask for less, validate helpfully and protect user goodwill, applying Wroblewski's form research, Baymard's checkout findings and Krug's reservoir of goodwill. Use when building or reviewing any form, sign-up, registration, checkout, application, onboarding or settings flow, or when completion rates are low or users abandon partway through.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "design/copy/actionable-error-messages, design/forms/accept-any-formatting, design/forms/every-field-is-a-cost, design/forms/explain-why-you-ask, design/forms/labels-above-familiar-fields, design/forms/no-forced-accounts, design/forms/reservoir-of-goodwill, design/forms/validate-after-field"
  updated: "2026-11-28"
---

# Forms and Onboarding

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

Forms are where a product asks something of people, and where the most measurable value is won or lost. Treat every field, rule and step as a withdrawal from the user's goodwill.

## When to apply

- Building or reviewing a form, sign-up, checkout, application or onboarding flow.
- Completion is low, or people abandon partway through.
- For destructive form actions, also use `design-error-prevention`. For implementing input behavior in shared components, use `coding-frontend-ux-contracts`.

## Principles

1. **Every field is a cost.** Each field must have an owner and a reason. Delete or defer the rest, and ask optional profile questions after the user's first success.
2. **Never ask for what you already know.** Pre-fill from earlier steps, connected accounts and imports, and ask only for confirmation.
3. **Value before account.** Let people finish their main task without first creating an account. Offer to save details afterwards.
4. **Show the payoff, explain sensitive fields.** Say what people will get before asking for effort, and give one line of "why" next to any field they might hesitate over.
5. **Validate after each field.** Check on blur, near the field. Not on every keystroke, and not only on submit.
6. **Accept any reasonable formatting.** Strip spaces and dashes in code, and display the normalized value. Never reject formatting.
7. **Lay out for speed.** One column, labels above inputs for familiar data, the right mobile keyboard, autofill support. Placeholders are not labels.
8. **Errors explain and guide.** Say what's wrong and how to fix it, in the user's terms.
9. **Guard the reservoir of goodwill.** Avoid hiding information, punishing people for doing things their way, fake sincerity and obstacles. Anticipate questions, and help people recover.

## Process

1. List every field with its owner, its purpose and what breaks without it. Cut or defer what has no answer.
2. Mark each remaining field: already known (pre-fill), sensitive (explain), or format-prone (normalize).
3. Decide what can wait until after the user's first success, and whether an account is truly needed up front.
4. Lay out the form: one column, top labels, sensible grouping, input types and autocomplete attributes.
5. Write validation rules (on blur) and the error message for each failure.
6. Walk it on a phone, as a hurried first-timer, and fix every hesitation.

## Checklist

- [ ] Every field has a named owner and purpose; the rest is deleted or deferred.
- [ ] Known data is pre-filled.
- [ ] No forced account before the main task, unless the product truly requires it.
- [ ] Sensitive fields carry a one-line reason; the payoff is visible up front.
- [ ] Validation fires on blur, with messages next to the field.
- [ ] Formatted input (spaces, dashes) is accepted and normalized.
- [ ] One column, top labels, correct keyboard types, autofill works.

## Example

**Before:** sign-up asks for name, email, password, company size, phone and job title, and rejects "555-123-4567".

**After:** email and password only, then the product. Company size and role are asked on the first-success screen ("so we can suggest a setup"). The phone field, if needed later, accepts any format and says why it's needed.
