---
id: coding/frontend/emphasis-tokens
title: Express text emphasis as a few semantic tokens
domain: coding
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [coding-frontend-ux-contracts, design-visual-hierarchy]
hooks: []
updated: 2026-11-28
---

# Express text emphasis as a few semantic tokens

> **Rule:** Define a small set of semantic text-emphasis levels (for example primary, secondary, tertiary), expressed through color and weight, and use only those instead of ad-hoc font sizes and colors.

Visual hierarchy depends on consistent, limited contrast between levels of importance. When every component picks its own font size, grey and weight, hierarchy erodes into noise. *Refactoring UI* suggests building emphasis mostly from color and weight, and notes that two font weights are usually enough.

Semantic tokens (`text-primary`, `text-secondary`, `text-tertiary`) encode the *role* of the text, so de-emphasizing something is a one-word change, and the whole product stays consistent.

## Why it works

A small set of levels is easy to apply correctly and easy to review. Semantic naming also lets you retheme (dark mode, a louder brand) without touching every component.

## When it doesn't apply

Headings and display text still need a type scale. Tokens complement it, they don't replace it. Brands differ in volume (a gaming community can be louder than a finance app), but the hierarchy rules stay the same. Only the brand layer changes.

## Example

```css
:root {
  --text-primary:   hsl(220 15% 15%);  /* main content */
  --text-secondary: hsl(220 10% 40%);  /* supporting info */
  --text-tertiary:  hsl(220 8% 60%);   /* metadata, hints */
  --weight-regular: 400;
  --weight-strong:  600;
}
```
A lint rule can flag raw hex colors and one-off font weights in component styles.

## Go deeper

- Original idea: Adam Wathan and Steve Schoger, *Refactoring UI*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 5.

## Related

- [Emphasize by de-emphasizing](../../design/visual-hierarchy/emphasize-by-de-emphasizing.md)
- [Use labels as a last resort](../../design/copy/labels-last-resort.md)
