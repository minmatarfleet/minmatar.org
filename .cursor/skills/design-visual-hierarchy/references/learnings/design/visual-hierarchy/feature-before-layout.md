---
id: design/visual-hierarchy/feature-before-layout
title: Design a feature before the layout
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-visual-hierarchy]
hooks: []
updated: 2026-11-28
---

# Design a feature before the layout

> **Rule:** Start by designing one real task end to end, and let the app shell (navigation, sidebar, header) grow from what tasks need.

*Refactoring UI* warns against starting a new product by designing the shell: the nav bar, the sidebar, the header, the empty grid. Without real content, those decisions are guesses, and the content later has to be forced into them.

Instead, design one meaningful task, with realistic data, from start to finish. Then the next. The shell emerges from what those tasks actually need.

## Why it works

Layout serves content. Designing with real tasks surfaces the real hierarchy (what matters on this screen) and the real navigation needs (where people go next), and avoids generic structures that fit nothing well.

## When it doesn't apply

When you're adding a feature to an existing product with an established shell, the shell is a constraint to work within, not something to redesign. Some structural decisions (platform conventions, accessibility landmarks) are known up front.

## Example

Building a recipe app: rather than starting with "sidebar with categories, top bar with search, grid of cards", design *cook this recipe* first, with real ingredients, steps and timers on a phone propped up in a kitchen. That reveals what the app really needs: big text, a screen that stays awake, and step-by-step navigation.

## Go deeper

- Original idea: Adam Wathan and Steve Schoger, *Refactoring UI*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 5.

## Related

- [Emphasize by de-emphasizing](emphasize-by-de-emphasizing.md)
