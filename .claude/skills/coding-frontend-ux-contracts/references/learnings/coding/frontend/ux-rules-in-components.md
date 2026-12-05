---
id: coding/frontend/ux-rules-in-components
title: Build UX rules into shared components
domain: coding
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Build UX rules into shared components

> **Rule:** Encode repeatable UX rules as the defaults and required props of shared components, so each feature gets them automatically instead of choosing them.

Many usability rules are decisions teams keep re-making, feature by feature: validate on blur, accept formatted numbers, state the consequence in a confirmation, allow one primary button per view, show the test-mode banner. Each team makes the decision slightly differently, and some forget.

Move those decisions into the design system:

- the input component validates on blur and normalizes known formats by default;
- the destructive-action dialog *requires* consequence text and an affected count, so a bare "Are you sure?" doesn't compile;
- the layout component shows the environment banner whenever not in production.

## Why it works

A default applies everywhere, including in features written in a hurry. A required prop turns a review comment ("please say what this deletes") into a type error. Consistency also helps users, who learn one behavior that holds across the product.

## When it doesn't apply

Don't encode rules that need judgment (wording, hierarchy for a specific screen) as rigid component logic. Provide escape hatches for genuine exceptions, and make using them visible in code review.

## Example

```tsx
<DestructiveAction
  action="Delete project"
  consequence="Removes 214 files and 3 automations"
  affectedCount={214}
  undoWindowDays={30}
  onConfirm={deleteProject}
/>
// Omitting `consequence` is a type error, not a review comment.
```

## Go deeper

- Original idea: Design-system practice described in the course; Nielsen's heuristics; Luke Wroblewski, *Web Form Design*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapters 5, 8 and 9.

## Related

- [Confirmations name the specific consequence](../../design/errors/specific-confirmations.md)
- [Validate each field after it's completed](../../design/forms/validate-after-field.md)
- [Accept any reasonable formatting](../../design/forms/accept-any-formatting.md)
- [One primary action per view](../../design/visual-hierarchy/one-primary-action.md)
- [Test and live modes must look physically different](../../design/errors/test-live-distinct.md)
