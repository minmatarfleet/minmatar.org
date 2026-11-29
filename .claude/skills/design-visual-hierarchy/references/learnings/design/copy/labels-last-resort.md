---
id: design/copy/labels-last-resort
title: Use labels as a last resort
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-interface-copy, design-visual-hierarchy]
hooks: []
updated: 2026-11-28
---

# Use labels as a last resort

> **Rule:** When the format or context already says what a value is, show the value without a label, or with a small, quiet one.

"Balance: $142.50" gives the label and the value the same weight, but the dollar sign already says it's money. Adam Wathan and Steve Schoger (*Refactoring UI*) suggest folding the label into the value ("$142.50 available") or making it small and grey so the value dominates.

The same goes for "Members: 487" (write "487 members") or "Status: Active" (use a green *Active* badge).

## Why it works

Labels compete with the data for attention. When people scan a card or a dashboard, the value is what they're looking for, and a label at full weight doubles the reading for no new information.

## When it doesn't apply

Dense reference screens (a spec sheet, a settings page, a table of properties) are scanned *by label*: people look for "Weight" to find the weight. Keep the labels there, as quiet text.

## Example

A contact card with *Name: Ana Ruiz / Email: …/ Phone: …* becomes the name in bold, then the email and phone beneath it in plain text. The formats make it obvious which is which.

## Go deeper

- Original idea: Adam Wathan and Steve Schoger, *Refactoring UI*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 4.

## Related

- [Emphasize by de-emphasizing](../visual-hierarchy/emphasize-by-de-emphasizing.md)
