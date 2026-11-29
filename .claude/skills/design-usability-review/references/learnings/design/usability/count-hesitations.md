---
id: design/usability/count-hesitations
title: Count hesitations, not clicks
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Count hesitations, not clicks

> **Rule:** Judge a flow by how many times someone has to stop and think, not by how many clicks it takes; each step should be a mindless, unambiguous choice.

"Everything within three clicks" has driven many bad redesigns, cramming options together so that every choice becomes harder. Krug's second law replaces it: *it doesn't matter how many times I have to click, as long as each click is a mindless, unambiguous choice.*

Think of the game Twenty Questions. "Animal, vegetable or mineral?" is a great first question because anyone can answer it instantly. The cost of a step is not the click. It's the doubt.

## Why it works

Doubt is what makes people slow, makes them abandon a flow, or makes them pick wrong. A click with an obvious answer takes a fraction of a second and builds confidence. A single click among ambiguous options can take longer than three easy ones.

## When it doesn't apply

Very frequent actions done by experts all day are worth shortening, even at some cost in clarity: shortcuts, bulk actions, "repeat last". Add those as accelerators alongside the clear path, not instead of it.

## Example

**Fewer clicks, more doubt:** one screen with 18 report types in a single dropdown.

**More clicks, no doubt:** "What do you want to report on?" with *Sales / Customers / Inventory*, then three or four clear options within that choice.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (second law of usability).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 3.

## Related

- [Offer fewer choices, and make them unequal](fewer-unequal-choices.md)
- [Slips and mistakes need different fixes](../errors/slips-vs-mistakes.md)
