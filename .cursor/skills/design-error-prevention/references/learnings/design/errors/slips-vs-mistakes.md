---
id: design/errors/slips-vs-mistakes
title: Slips and mistakes need different fixes
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-error-prevention]
hooks: []
updated: 2026-11-28
---

# Slips and mistakes need different fixes

> **Rule:** When users err, work out whether it was a slip (right intention, wrong action) or a mistake (wrong intention), and fix slips with layout and undo, and mistakes with better models and visible consequences.

Norman titles his chapter on error *Human Error? No, Bad Design* and separates two kinds:

- **Slips**: you meant the right thing, and your hands did something else. *Capture slips* happen when a habitual action takes over (tapping where a button usually is). *Mode errors* happen when one control means different things in different states.
- **Mistakes**: your plan was wrong because your understanding was wrong.

They need different fixes. Slips are fixed with layout, spacing, distinct appearance and undo. Mistakes are fixed with clearer conceptual models, feedback, and showing the consequence before commit.

## Why it works

Applying the wrong fix wastes effort. A bigger confirmation dialog doesn't fix a mistake, because the user will confidently confirm the wrong thing. Better explanation text doesn't fix a slip, because the user already knew.

## When it doesn't apply

Real incidents are often mixed, or ambiguous even after investigation. When unsure, apply both kinds of fix to high-stakes actions.

## Example

Users keep archiving instead of replying, because *Archive* sits where *Reply* is in a similar app: a capture slip. Fix: move it, and offer undo. Users schedule posts for the wrong day because they believe times are in UTC: a mistake. Fix: show times in their time zone, and preview "Publishes Tuesday 9:00 (your time)".

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (human error).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 8.

## Related

- [Prevent, then undo, then confirm](prevent-undo-confirm.md)
- [Show the consequence before commit](../interaction/show-consequence-before-commit.md)
