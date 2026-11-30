---
id: design/errors/specific-confirmations
title: Confirmations name the specific consequence
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-error-prevention, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Confirmations name the specific consequence

> **Rule:** Never ship a bare "Are you sure?"; every confirmation states exactly what will happen, with names, counts or amounts.

People who confirm the same dialog dozens of times learn to click through it without reading it. The confirmation becomes part of the action. The Hawaii false missile alert (2018) went out after an operator chose the live template from a menu and then clicked "yes" to a generic "Are you sure that you want to send this Alert?".

A confirmation that works states the consequence in a way that breaks the habit: "Send a LIVE alert to every phone in the state?" or "Delete *Website redesign* and its 214 files?"

## Why it works

Specific details force a moment of recognition ("wait, 214 files?") that a generic question never triggers. They also give reviewers something concrete to check.

## When it doesn't apply

Don't add confirmations to reversible actions. Use undo there instead. Keep the confirmation short. The point is one striking detail, not a paragraph.

## Example

**Weak:** "Are you sure?" [Cancel] [OK]

**Strong:** "Delete the workspace *acme-prod*? 31 members lose access, and 1,204 documents are removed after 30 days." Then type the workspace name to confirm, and the button reads *Delete acme-prod*.

Enforce it in code: make the destructive-action component *require* consequence text and an affected count.

## Go deeper

- Original idea: Jakob Nielsen, *10 Usability Heuristics*; the FCC report on the 2018 Hawaii false missile alert.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 8.

## Related

- [Build UX rules into shared components](../../coding/frontend/ux-rules-in-components.md)
- [Prevent, then undo, then confirm](prevent-undo-confirm.md)
- [Show the consequence before commit](../interaction/show-consequence-before-commit.md)
