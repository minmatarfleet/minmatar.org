---
id: design/navigation/title-matches-link
title: Page titles match the link that led there
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-usability-review, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Page titles match the link that led there

> **Rule:** Make each page's visible heading use the same words as the navigation item or link that leads to it.

If the navigation says "Members" and the page heading says "Roster Management", the first feeling on arrival is doubt: did I land in the right place? Krug lists this among the navigation rules products break most often.

The reliable fix is technical as well as editorial. Generate the nav label and the page title from the same source, so they can't drift apart.

## Why it works

The label someone clicked is their prediction of what they'll get. A matching heading confirms the prediction instantly. A mismatch forces them to work out whether the two names refer to the same thing.

## When it doesn't apply

Titles can add specifics beyond the link (a nav item "Projects" leading to "Projects: Website redesign"), as long as the clicked words are recognizably there.

## Example

Navigation item: *Invoices*. Page heading: *Invoices*. Browser tab: *Invoices · Acme Books*. All three come from one route definition, so renaming the section renames everything.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 6.

## Related

- [Derive nav labels and page titles from one source](../../coding/frontend/single-source-nav-titles.md)
- [Every page passes the trunk test](trunk-test.md)
- [Use the user's vocabulary, not the system's](../usability/users-vocabulary.md)
