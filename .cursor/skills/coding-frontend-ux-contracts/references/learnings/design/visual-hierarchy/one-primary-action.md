---
id: design/visual-hierarchy/one-primary-action
title: One primary action per view
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-visual-hierarchy, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# One primary action per view

> **Rule:** Give each screen or dialog at most one primary-styled button; style every other action as visibly quieter secondary or tertiary.

The primary button style says *this is what you came here to do*. Use it twice and that message disappears: a screen with three primary buttons effectively has none, and the visitor has to read all three to decide.

A design system makes this easy to keep: primary, secondary and tertiary button styles that look clearly different, and a rule (or lint check) that a view renders only one primary.

## Why it works

The primary action is the answer to the three-second visitor's question, "what do I do here?". A single obvious answer removes a hesitation. Several equal answers create one.

## When it doesn't apply

Some screens offer two genuinely equal choices ("Accept" / "Decline" an invitation). Style them as a balanced pair, not as two primaries. Destructive actions should never be the primary style unless the whole screen exists to confirm that destruction.

## Example

A project page with *Edit*, *Share* and *Export* all as solid blue buttons becomes: *Share* as the primary (it's the common task here), *Edit* as an outlined secondary button, and *Export* in the overflow menu.

Checkable rule: count the primary buttons per screen in production. More than one is a hierarchy bug.

## Go deeper

- Original idea: Adam Wathan and Steve Schoger, *Refactoring UI*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 5.

## Related

- [Emphasize by de-emphasizing](emphasize-by-de-emphasizing.md)
- [Build UX rules into shared components](../../coding/frontend/ux-rules-in-components.md)
