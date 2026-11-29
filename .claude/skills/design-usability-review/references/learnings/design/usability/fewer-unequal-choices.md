---
id: design/usability/fewer-unequal-choices
title: Offer fewer choices, and make them unequal
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Offer fewer choices, and make them unequal

> **Rule:** Reduce the number of options shown at once, and make the common ones visibly more prominent than the rare ones.

**Hick's law** says decision time grows with the number and complexity of the options. It bites hardest when the options are unfamiliar and look equally important. Twelve identical tiles force the reader to evaluate all twelve. Two prominent tiles and a "More" link let them decide almost instantly.

The fix is rarely to delete features. Rank them by how often people need them, and show the ranking visually.

## Why it works

Equal visual weight tells people that all options are equally likely to be the right one, so they have to read and compare every one. Unequal weight encodes your knowledge of what people usually want, which is exactly the help they need.

## When it doesn't apply

When people genuinely choose among peers (products in a catalogue, files in a folder), equal weight is honest, and the remedy is grouping, sorting and search rather than ranking. Don't hide rare but critical options so deeply that people can't find them when they need them.

## Example

A settings page with 40 toggles: sort them by how often people change them, show the top five, and collapse the rest under "Advanced". An admin home page with twelve equal tiles: show the two weekly tasks large, and the other ten as a quiet list.

## Go deeper

- Original idea: Hick's law, as collected in Jon Yablonski, *Laws of UX*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 3.

## Related

- [Emphasize by de-emphasizing](../visual-hierarchy/emphasize-by-de-emphasizing.md)
- [Count hesitations, not clicks](count-hesitations.md)
