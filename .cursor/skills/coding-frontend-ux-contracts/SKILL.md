---
name: coding-frontend-ux-contracts
description: Implement usability rules in frontend code as shared component defaults, required props, tokens and lint checks, so every feature gets them automatically. Use when building or reviewing design-system components (buttons, inputs, dialogs, page layouts, navigation), frontend routing, date and time display, synced or cached data views, or when a UX rule keeps being missed in code review.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "coding/frontend/emphasis-tokens, coding/frontend/show-data-freshness, coding/frontend/single-source-nav-titles, coding/frontend/utc-store-local-display, coding/frontend/ux-rules-in-components, design/errors/specific-confirmations, design/errors/test-live-distinct, design/forms/accept-any-formatting, design/forms/validate-after-field, design/interaction/feedback-for-slow-actions, design/navigation/title-matches-link, design/visual-hierarchy/one-primary-action"
  updated: "2026-11-28"
---

# Frontend UX Contracts

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

Many usability rules are decisions teams re-make in every feature, and sometimes forget. Encode them once, in shared components, types, tokens and lint rules, so the right behavior is the default and the wrong one is hard to write.

## When to apply

- Building or changing shared UI components, layouts, routing or design tokens.
- Reviewing frontend code where a UX rule keeps slipping through.
- Implementing anything that displays times, synced data, or destructive actions.
- For *which* rules to apply and why, see the `design-*` skills. This skill is about making them stick in code.

## Principles

1. **Rules live in components, not features.** Defaults and required props carry the rule: a missing consequence is a type error, not a review comment. Provide explicit escape hatches, and make their use visible in review.
2. **Destructive actions require their consequence.** The destructive-action component requires `consequence` text and an affected count, and supports undo windows. There is no bare "Are you sure?" component.
3. **Inputs validate on blur and normalize formatting** by default: spaces and dashes are stripped for numeric identifiers, the normalized value is shown, errors appear next to the field.
4. **One primary button per view.** Enforce it with a lint rule or a layout-level check.
5. **One source for names.** Route definitions own the user-facing label. The nav item, page heading, breadcrumb and document title all derive from it.
6. **Emphasis comes from semantic tokens.** A few text levels (primary, secondary, tertiary) and two weights, instead of raw colors and one-off sizes. Lint against raw values.
7. **Store times in UTC, display them locally.** Format timestamps per viewer at the edge. For cross-zone coordination, add the reference zone and a relative countdown. Keep intentionally local wall-clock times as local.
8. **Show freshness and status.** Synced or cached data shows "updated … ago" (and the refresh interval when known). Async actions expose progress and a result summary.
9. **Environment is always visible.** The layout renders a persistent banner or colored bar outside production or in test mode.

## Process

1. Find the repeated UX decisions in the codebase: grep for confirm dialogs, input validators, date formatting, hard-coded colors and page titles.
2. For each, pick the enforcement: a component default, a required prop or type, a token, or a lint rule.
3. Implement it in the shared layer, and migrate existing call sites. Prefer codemods over manual edits.
4. Add a lint or test that fails when the rule is bypassed (raw colors, more than one primary button, a title not derived from the route).
5. Document the escape hatch, and when it's acceptable.

## Checklist

- [ ] The destructive-action component requires consequence text and a count; no bare confirm dialogs exist.
- [ ] Inputs validate on blur and normalize separators by default.
- [ ] Nav label, page heading and document title come from one route definition.
- [ ] Text emphasis uses semantic tokens; lint flags raw colors and weights.
- [ ] Timestamps are stored in UTC and rendered in the viewer's zone.
- [ ] Synced data shows freshness; async actions show progress and results.
- [ ] Non-production and test environments show a persistent indicator.
- [ ] At most one primary button per view, enforced automatically.

## Example

```tsx
<DestructiveAction
  action="Delete project"
  consequence="Removes 214 files and 3 automations"
  affectedCount={214}
  undoWindowDays={30}
  onConfirm={deleteProject}
/>
// Omitting `consequence` fails type-checking.
```
