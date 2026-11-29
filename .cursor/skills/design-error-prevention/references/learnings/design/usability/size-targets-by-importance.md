---
id: design/usability/size-targets-by-importance
title: Size and place targets by importance and risk
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review, design-error-prevention]
hooks: []
updated: 2026-11-28
---

# Size and place targets by importance and risk

> **Rule:** Make the main action big and easy to reach, and make destructive actions smaller and further away.

**Fitts's law** says the time to hit a target depends on its size and distance: big, close targets are fast, and small, distant ones are slow. Designers usually apply this one way (make the main button big), but it works in both directions. Friction is a tool. A destructive action that is a little harder to hit is a little harder to hit by accident.

## Why it works

Speed and accuracy follow from geometry. Placing the frequent action under the thumb or near the cursor's natural resting point saves time on every use. Separating the dangerous action from it stops a habitual tap from landing in the wrong place.

## When it doesn't apply

Don't make destructive actions so hidden that people who need them can't find them (account deletion still has to be discoverable). For emergency actions that must be fast, like "stop the broadcast" or "lock my card", make them big *and* reversible instead.

## Example

In a mobile photo app, "Share" is a large button at the bottom, within thumb reach. "Delete album" sits at the end of a menu, in plain text, nowhere near "Share".

## Go deeper

- Original idea: Fitts's law, as collected in Jon Yablonski, *Laws of UX*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 3.

## Related

- [Prevent, then undo, then confirm](../errors/prevent-undo-confirm.md)
- [One primary action per view](../visual-hierarchy/one-primary-action.md)
