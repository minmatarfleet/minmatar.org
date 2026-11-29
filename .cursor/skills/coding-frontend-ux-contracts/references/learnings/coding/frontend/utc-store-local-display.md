---
id: coding/frontend/utc-store-local-display
title: Store times in UTC, display them in the viewer's time zone
domain: coding
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Store times in UTC, display them in the viewer's time zone

> **Rule:** Store and transmit timestamps in UTC, and render them in each viewer's own time zone, adding the reference zone and a relative time when people coordinate across zones.

Making people convert time zones in their head is a recognition-over-recall failure, and it's error-prone around daylight-saving changes. The fix belongs in code: store an unambiguous instant (UTC), and format it per viewer at the edge.

When a group coordinates across zones (an online event, a deadline, a shared schedule), show the local time *plus* the reference time and a countdown, so everyone can check they agree.

## Why it works

UTC storage avoids ambiguity and daylight-saving bugs in the data. Rendering in local time removes the mental arithmetic for every viewer. A countdown is time-zone-free, so it's a cross-check that never needs converting.

## When it doesn't apply

Some times are intentionally *local wall-clock* times ("store opens at 9:00" in each city, a birthday). Store those as local date-times with their zone, not converted instants.

## Example

An event stored as `2026-03-14T19:00:00Z` shows a viewer in Berlin "Sat 14 Mar, 20:00 (your time) · 19:00 UTC · starts in 2 h 14 min".

## Go deeper

- Original idea: Applied from *recognition rather than recall* (Nielsen) and working-memory limits (Weinschenk).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 3.

## Related

- [Let people recognize, not remember](../../design/usability/recognition-over-recall.md)
