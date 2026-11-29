---
id: design/interaction/feedback-for-slow-actions
title: Give clear, informative feedback, especially for slow actions
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Give clear, informative feedback, especially for slow actions

> **Rule:** Respond to every action immediately, and for anything slow or asynchronous say what happened, what happens next, when, and how the user will know.

Feedback is Norman's term, and Nielsen's first heuristic: *visibility of system status*. Fast actions need an instant visible response. Slow, asynchronous work (payments, imports, syncs, background jobs) is where feedback usually dies. "Request submitted" is honest but useless.

Good feedback for slow work answers four questions: *What did you receive? What happens next? How long will it take? How will I know?*

## Why it works

Without feedback, people repeat actions (double payments, duplicate submissions), assume the product is broken, or open support tickets. Clear status turns waiting from anxiety into a known quantity.

## When it doesn't apply

Don't over-notify trivial, instant actions with toasts and emails; a simple state change is enough. Keep the time estimates honest ("usually 1-2 business days"), never falsely precise.

## Example

- "Import submitted" becomes a progress bar, then "9,982 contacts imported, 18 skipped. See why."
- "Transfer submitted" becomes "We received your $1,250 transfer. It usually arrives in 1-2 business days. We'll email you when it lands."

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (feedback); Jakob Nielsen, *10 Usability Heuristics* (1: visibility of system status).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 7.

## Related

- [Show how fresh synced or cached data is](../../coding/frontend/show-data-freshness.md)
- [Show the consequence before commit](show-consequence-before-commit.md)
