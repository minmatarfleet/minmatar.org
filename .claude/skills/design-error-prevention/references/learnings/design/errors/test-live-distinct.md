---
id: design/errors/test-live-distinct
title: Test and live modes must look physically different
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: check
skills: [design-error-prevention, coding-frontend-ux-contracts]
hooks: []
updated: 2026-11-28
---

# Test and live modes must look physically different

> **Rule:** In any tool that can act on production, money or real people, make test or sandbox mode look unmistakably different (a colored bar, a persistent banner), and never put test and live one dropdown apart.

When test and live look the same, the difference lives only in the user's memory, which fails under stress and habit. Payment platforms that show a bright, persistent test-mode indicator are a familiar model.

After the Hawaii false missile alert, the FCC's recommendations included separating live from test, labelling tests unmistakably, and requiring two people to send a live alert.

## Why it works

A persistent visual difference turns a fact you have to remember ("am I in test mode?") into one you can see. It also makes screenshots and screen-shares self-explanatory.

## When it doesn't apply

Products without a test mode don't need one invented for this. Where staging environments exist, the same principle applies to them: make *production* look different.

## Example

An admin console shows a striped orange bar across the top and "TEST DATA" in the header whenever sandbox mode is on. Switching to live is a separate, deliberate action with its own confirmation. It's never an item in the same dropdown as the test templates.

## Go deeper

- Original idea: The FCC report on the 2018 Hawaii false missile alert; common payment-platform practice.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 8.

## Related

- [Confirmations name the specific consequence](specific-confirmations.md)
- [Build UX rules into shared components](../../coding/frontend/ux-rules-in-components.md)
