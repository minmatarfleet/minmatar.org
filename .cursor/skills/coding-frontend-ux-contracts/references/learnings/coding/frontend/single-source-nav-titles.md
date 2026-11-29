---
id: coding/frontend/single-source-nav-titles
title: Derive nav labels and page titles from one source
domain: coding
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Derive nav labels and page titles from one source

> **Rule:** Define each route's user-facing name once, and generate the navigation label, page heading, breadcrumb and document title from that definition.

When the nav label, the page heading and the browser tab title are typed separately, they drift: someone renames the page and forgets the menu. Users then click "Members" and land on "Roster Management", and lose a moment wondering whether they're in the right place.

A single route definition with a display name (plus an optional longer title) prevents drift, because there's only one place to change.

## Why it works

Consistency here is a usability requirement (titles must match the link that led there). It's easy to break by accident and tedious to check by eye, which makes it ideal to enforce in code.

## When it doesn't apply

Pages with dynamic titles (a specific project's name) should still include the section name from the route definition, in the breadcrumb or as a prefix.

## Example

```ts
export const routes = {
  invoices: { path: "/invoices", label: "Invoices" },
  team:     { path: "/team",     label: "Team" },
};
// <NavItem route={routes.invoices} /> and <PageHeader route={routes.invoices} />
// both render routes.invoices.label; document.title is derived from it too.
```

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (page names match what was clicked).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 6.

## Related

- [Page titles match the link that led there](../../design/navigation/title-matches-link.md)
- [Every page passes the trunk test](../../design/navigation/trunk-test.md)
