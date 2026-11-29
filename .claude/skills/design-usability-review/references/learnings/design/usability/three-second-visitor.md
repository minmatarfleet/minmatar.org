---
id: design/usability/three-second-visitor
title: Design for a three-second, half-attentive visitor
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Design for a three-second, half-attentive visitor

> **Rule:** Assume every screen gets about three seconds from someone who is half paying attention, and put what they must understand in the heading, the main button label or the first words of a line.

Designers picture a user who reads the page, weighs the options and picks the best one. Krug spent years watching real people and found something else:

- **People scan, they don't read.** Jakob Nielsen estimated that people read at most 28% of the words on an average page, and more likely about 20%.
- **People satisfice.** They take the first option that seems good enough, not the best one.
- **People muddle through.** They invent a working theory of how something works and rarely revise it.

Design for that person. The careful reader will be fine anyway.

## Why it works

Satisficing is rational: people are busy, a wrong guess usually costs little, and weighing every option rarely pays off. Muddling through is where support tickets come from. A user's fragile theory of the interface works until the day it doesn't.

## When it doesn't apply

The famous "F-shaped" reading pattern mostly appears when content lacks structure. Good headings and front-loaded words change how people scan, so treat scanning as something your layout can shape, not a fixed law. Long-form reading (articles, documentation people chose to read) gets more attention.

## Example

A notification sends forty people to the same event page at once, each glancing at it for a few seconds. The page that works leads with the event's name, the start time in the reader's own time zone, and one "I'm in" button. The page that fails leads with a paragraph of background, and puts the time inside it.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*, chapter 2; Jakob Nielsen's 2008 reading analysis; Nielsen Norman Group's eye-tracking research.
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 2.

## Related

- [Design for perpetual intermediates](perpetual-intermediates.md)
- [Cut happy talk and instructions](../copy/cut-happy-talk.md)
