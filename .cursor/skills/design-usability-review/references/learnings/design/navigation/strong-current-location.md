---
id: design/navigation/strong-current-location
title: Make "you are here" stronger than feels necessary
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Make "you are here" stronger than feels necessary

> **Rule:** Highlight the current section and page clearly enough that it stands out at a glance; if it looks just right to the designer, make it about twice as strong.

Navigation should show where you are: the current tab, the active sidebar item, a breadcrumb. These indicators are usually far too subtle, like a one-pixel underline or slightly darker grey text. Krug's rule of thumb: if a designer thinks the highlight sticks out like a sore thumb, it probably needs to be twice as strong.

## Why it works

Designers know where they are, so they underestimate how much signal a newcomer needs. A visitor scanning in a hurry won't notice subtle differences, and then can't answer the trunk test's "where am I?" question.

## When it doesn't apply

Keep the current-location style distinct from hover and focus styles, so that the three states don't blur together.

## Example

A sidebar where the active item differs only by a slightly darker grey becomes: the active item gets a filled background, bold text, and an accent bar on its left edge.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 6.

## Related

- [Every page passes the trunk test](trunk-test.md)
