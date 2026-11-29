---
id: design/copy/do-the-math-for-users
title: Do the math for the user
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-interface-copy]
hooks: []
updated: 2026-11-28
---

# Do the math for the user

> **Rule:** When a rule implies a calculation (a deadline, a total, a conversion), have the system work it out and show the answer, instead of explaining the rule.

Interfaces often explain a rule and leave the calculation to the reader: "Orders must be placed at least three business days before the delivery date." The reader then has to count business days on a calendar. The system already knows the date, the calendar and the rule, so it should state the result.

This is the *recognition over recall* principle applied to arithmetic.

## Why it works

Mental arithmetic is slow and error-prone, especially with business days, time zones, percentages and tax. Showing the answer removes a step and a whole class of mistakes, and makes the screen shorter.

## When it doesn't apply

Keep the rule available (a tooltip or a "Why?" link) for people who need to understand or plan around it. When the inputs are uncertain, show the assumption ("assuming delivery to the address on file").

## Example

**Before:** "Please note that orders must be placed at least three (3) business days prior to the desired delivery date."

**After:** "Order by Thursday, Mar 27 to get it Tuesday, Apr 1."

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 4.

## Related

- [Let people recognize, not remember](../usability/recognition-over-recall.md)
- [Cut happy talk and instructions](cut-happy-talk.md)
