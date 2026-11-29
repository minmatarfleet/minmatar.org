---
id: design/visual-hierarchy/obvious-clickability
title: Make clickable things unmistakably clickable
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-visual-hierarchy]
hooks: []
updated: 2026-11-28
---

# Make clickable things unmistakably clickable

> **Rule:** Give every interactive element a consistent visual signal of interactivity, and never let static elements share it.

Krug lists "make it obvious what's clickable" among the essentials of billboard design. In Don Norman's terms, the problem is usually the **signifier**: on a screen almost anything *can* be tapped (the affordance), so what matters is the cue that tells people *what* will respond.

Treat clickability as a contract in your design system. Links, buttons and tappable cards each have a look, and static content never borrows it.

## Why it works

When interactive and static things look alike, people have to test by hovering and clicking, which is exactly the thinking we want to remove. They also miss features that look like decoration, and click on decoration that looks like a feature.

## When it doesn't apply

Dense data tables where whole rows open details can use a subtler cue (a hover state, a chevron at the end), as long as it's consistent across the product.

## Example

A list of order cards where some cards open the order and others are just summaries, styled identically. Fix: give the tappable ones a chevron and a hover state, and render summaries as plain text blocks without card chrome.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (billboard design); Don Norman, *The Design of Everyday Things* (signifiers).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapters 5 and 7.

## Related

- [Make controls map clearly to their effects](../interaction/unambiguous-mapping.md)
- [Follow the conventions of the apps your users already use](../usability/follow-familiar-conventions.md)
