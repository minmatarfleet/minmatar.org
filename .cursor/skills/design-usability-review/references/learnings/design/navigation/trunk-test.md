---
id: design/navigation/trunk-test
title: Every page passes the trunk test
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Every page passes the trunk test

> **Rule:** Make sure every page, especially those reached from a deep link, answers at a glance: what site this is, what page I'm on, the major sections, my options here, where I am, and how to search.

Krug's thought experiment: you're blindfolded, driven around in a car trunk, and dropped on a random page deep inside a site. When the blindfold comes off, can you answer, without hesitating:

1. What site is this?
2. What page am I on?
3. What are the major sections?
4. What are my options at this level?
5. Where am I in the scheme of things?
6. How can I search?

This matters more today than when Krug wrote it, because people increasingly arrive deep (from an email, a chat notification or a shared link) rather than through the home page.

## Why it works

A deep-linked visitor has no context from the path that led there. If the page doesn't orient them by itself, they can't tell whether they're in the right place, how to do a related task, or how to get back.

## When it doesn't apply

Single-purpose pages (a payment confirmation, a one-off form) need less navigation. They still need the site identity, the page name and a clear way out.

## Example

A chat notification says "3 items need your approval" and links straight to an approval page. That page shows the product logo, the page name "Approvals" (matching the notification), a breadcrumb back to the section, and the item list with clear actions. A bare form with no header fails the test.

Try it: screenshot five random deep pages, show them to someone outside the team, and ask the six questions. Every hesitation is a bug.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think* (the trunk test).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 6.

## Related

- [Page titles match the link that led there](title-matches-link.md)
- [Make "you are here" stronger than feels necessary](strong-current-location.md)
