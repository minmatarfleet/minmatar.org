---
id: coding/frontend/show-data-freshness
title: Show how fresh synced or cached data is
domain: coding
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Show how fresh synced or cached data is

> **Rule:** Wherever the interface shows data that comes from a cache, a sync or an external API, display when it was last updated, and when it will refresh if that's predictable.

Data that is cached or synced from another system lags behind reality, sometimes by an hour or more. Users who don't know that assume the product is broken ("I just changed that, why doesn't it show?") and repeat their action or contact support.

A small freshness line ("Updated 14 min ago · next refresh in ~45 min") is feedback about system status. It turns a perceived bug into an expected delay.

## Why it works

Visibility of system status is the first usability heuristic. A visible freshness indicator also gives people a way to decide whether to wait, refresh manually, or check the source.

## When it doesn't apply

Real-time data (live chat, collaborative editing) doesn't need it. Show it only when staleness is plausible and matters. Use a manual "Refresh now" only if refreshing is cheap and allowed.

## Example

A dashboard showing data imported from an analytics provider displays, under the chart: "Data from 10:42 · refreshes hourly · Refresh now". The component takes `lastUpdated` and `refreshInterval` as props, so every synced widget shows it the same way.

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (feedback); Jakob Nielsen, *10 Usability Heuristics* (1: visibility of system status).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 7.

## Related

- [Give clear, informative feedback, especially for slow actions](../../design/interaction/feedback-for-slow-actions.md)
