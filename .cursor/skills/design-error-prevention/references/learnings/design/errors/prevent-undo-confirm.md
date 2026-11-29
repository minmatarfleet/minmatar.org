---
id: design/errors/prevent-undo-confirm
title: Prevent, then undo, then confirm
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-error-prevention]
hooks: []
updated: 2026-11-28
---

# Prevent, then undo, then confirm

> **Rule:** Protect against errors in this order: remove the error-prone condition; otherwise make the action undoable; only for truly irreversible actions, confirm with the specific consequence.

Nielsen's heuristics give an order of preference:

1. **Prevent the error** (heuristic 5): remove the error-prone condition, constrain the input, or check before commit.
2. **Offer undo** (heuristic 3, user control and freedom): let the action happen, and make it easy to reverse.
3. **Confirm with specifics**: only when the action truly cannot be undone.

A generic "Are you sure?" comes last and is the weakest option.

## Why it works

Undo works with people's habits instead of against them: it stays out of the way until it's needed, while a confirmation interrupts every time, even when nothing is wrong. Prevention is better still, because the error never happens.

## When it doesn't apply

Some actions can't be undone by nature (sending an email outside your system, a wire transfer, publishing to the public). There, use a grace period ("sending in 10 seconds… Undo") or a specific confirmation.

## Example

| Action | Treatment |
|---|---|
| Archive a message | Instant, with an *Undo* toast |
| Delete a project | Schedule deletion; recoverable for 30 days |
| Remove a team member | Name them and their access; restorable for a day |
| Rotate an API key | List the integrations that will break; keep the old key valid briefly |
| Delete a shared template | Archive instead of delete, so existing links keep working |

## Go deeper

- Original idea: Jakob Nielsen, *10 Usability Heuristics* (3 and 5).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 8.

## Related

- [Confirmations name the specific consequence](specific-confirmations.md)
- [Prefer constraints to error messages](../interaction/constraints-over-errors.md)
- [Size and place targets by importance and risk](../usability/size-targets-by-importance.md)
