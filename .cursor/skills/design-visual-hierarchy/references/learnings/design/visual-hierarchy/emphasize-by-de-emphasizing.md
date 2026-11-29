---
id: design/visual-hierarchy/emphasize-by-de-emphasizing
title: Emphasize by de-emphasizing
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-visual-hierarchy]
hooks: []
updated: 2026-11-28
---

# Emphasize by de-emphasizing

> **Rule:** When the important thing doesn't stand out, make everything around it quieter, instead of making it bigger, bolder or redder.

A clear visual hierarchy does the reader's analysis for them: important things are more prominent, related things are grouped, and parts sit visibly inside their whole. When it works, people know what a screen contains before they read a word.

When something important is getting lost, the instinct is to boost it. *Refactoring UI* argues that the better fix is usually to turn down the competition: grey secondary text, mute inactive navigation, remove unnecessary backgrounds and borders.

## Why it works

Prominence is relative. Boosting one element starts an arms race, where everything gets louder until nothing stands out. Quieting the rest raises the important thing's relative weight and makes the whole screen calmer.

## When it doesn't apply

Genuinely urgent states (an outage, a failed payment) may need active emphasis such as color or an icon, not just quiet surroundings. Brand-heavy marketing pages can be louder overall. The rule is about *relative* emphasis.

## Example

A dashboard of twelve equally sized metric cards becomes: the one number this user is accountable for, large at the top with its trend; three supporting numbers below in smaller type; everything else moved to reports.

Quick test: squint at the screen. The boldest thing should be what the user most needs.

## Go deeper

- Original idea: Adam Wathan and Steve Schoger, *Refactoring UI*; Steve Krug, *Don't Make Me Think* (billboard design).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 5.

## Related

- [One primary action per view](one-primary-action.md)
- [Express text emphasis as a few semantic tokens](../../coding/frontend/emphasis-tokens.md)
- [Offer fewer choices, and make them unequal](../usability/fewer-unequal-choices.md)
