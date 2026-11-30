---
id: design/usability/users-vocabulary
title: Use the user's vocabulary, not the system's
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review, design-interface-copy]
hooks: []
updated: 2026-11-28
---

# Use the user's vocabulary, not the system's

> **Rule:** Name screens, navigation, fields and options with the words your users would say out loud, not the names from your schema, codebase or org chart.

Interfaces tend to mirror the data model they were built on: Entities, Tokens, Configs, Ledgers. Users think in their own nouns: My team, Projects, Billing. Because people satisfice and click the first label that seems close enough, user-shaped labels make that first guess right more often.

When a technical term matters (because people search for it in docs, or experts expect it), show the plain word first and the technical word second.

## Why it works

Every unfamiliar word forces a translation step ("what do they mean by *Provisioning*?"). That's the hesitation self-evident design tries to remove. Labels in the user's own words also match what they type into search and what they say in support requests.

## When it doesn't apply

Products for specialists should use the specialists' own terms of art (a radiology viewer says "DICOM"). The rule is about the *user's* vocabulary, which for experts is technical.

## Example

A schema-shaped navigation bar: *Orgs, Entities, Webhooks, Configs*. The same product with user-shaped navigation: *Team, Projects, Integrations, Billing*.

To find these words: list every noun in the interface, and mark the ones a customer would never say. Rename those, or pair each with the plain word.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapters 1 and 6.

## Related

- [Make screens self-evident; self-explanatory at minimum](self-evident-first.md)
- [Page titles match the link that led there](../navigation/title-matches-link.md)
