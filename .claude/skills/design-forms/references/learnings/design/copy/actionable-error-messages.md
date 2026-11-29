---
id: design/copy/actionable-error-messages
title: Error messages say what went wrong and how to fix it
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-interface-copy, design-forms]
hooks: []
updated: 2026-11-28
---

# Error messages say what went wrong and how to fix it

> **Rule:** Write every error message in plain language: what happened, in the user's terms, and the next step they can take.

Nielsen's ninth usability heuristic asks that error messages use plain language, precisely describe the problem, and suggest a solution. Most error messages fail at least one of these: they show a code, blame the user vaguely, or say what went wrong without saying what to do.

## Why it works

An error is the moment someone is most stuck and most frustrated. A message that tells them exactly what to do turns a dead end into one extra step, and saves a support ticket.

## When it doesn't apply

Don't leak internals or security-sensitive details ("user exists but password wrong" helps attackers). In those cases, stay deliberately vague, but still give a next step ("Check your details or reset your password").

## Example

- "Error 4012" becomes "This card is frozen. Unfreeze it to use it."
- "Token invalid" becomes "We lost access to your calendar. Connect it again to keep syncing."
- "403 Forbidden" becomes "Only workspace owners can change billing. Ask an owner, or request access."

## Go deeper

- Original idea: Jakob Nielsen, *10 Usability Heuristics* (9: help users recognize, diagnose and recover from errors).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 4.

## Related

- [Cut happy talk and instructions](cut-happy-talk.md)
- [Prevent, then undo, then confirm](../errors/prevent-undo-confirm.md)
