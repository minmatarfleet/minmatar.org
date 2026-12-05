---
id: design/usability/recognition-over-recall
title: Let people recognize, not remember
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Let people recognize, not remember

> **Rule:** Never make people carry information in their head from one place to another; show it where it's needed, in the form they need it.

Working memory is small. The famous "seven plus or minus two" overstates it: people reliably hold about three or four items, and fewer when distracted. That's why Nielsen's heuristic *recognition rather than recall* matters. Seeing something and recognizing it is easy. Remembering it from a previous screen is hard and error-prone.

The classic failures: making someone copy an ID from one page to type into another, remember a code from an email, or convert a time zone in their head.

## Why it works

Every item someone has to hold in memory takes attention away from the task and is a chance for error. Showing the information at the point of use removes both the effort and the error.

## When it doesn't apply

Security sometimes requires recall on purpose: passwords, one-time codes. Even then, help people do it (allow paste, show which code goes where).

## Example

An online event lists its start time as "19:00 UTC" for a worldwide audience, so everyone does the arithmetic and some get it wrong after a daylight-saving change. Show each viewer the time in their own time zone, with the reference time beside it and a live countdown.

## Go deeper

- Original idea: Susan Weinschenk, *100 Things Every Designer Needs to Know About People*; Jakob Nielsen, *10 Usability Heuristics* (6: recognition rather than recall).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 3.

## Related

- [Store times in UTC, display them in the viewer's time zone](../../coding/frontend/utc-store-local-display.md)
- [Do the math for the user](../copy/do-the-math-for-users.md)
