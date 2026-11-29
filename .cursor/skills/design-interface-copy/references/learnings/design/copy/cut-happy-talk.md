---
id: design/copy/cut-happy-talk
title: Cut happy talk and instructions
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-interface-copy]
hooks: []
updated: 2026-11-28
---

# Cut happy talk and instructions

> **Rule:** Delete welcome paragraphs and instructions that nobody needs; if a form or screen needs a paragraph of instructions, redesign the form or screen instead.

Krug's third law is deliberately outrageous: *get rid of half the words on each page, then get rid of half of what's left.* The ratio isn't literal. It corrects a near-universal urge to over-explain. He names two culprits:

- **Happy talk**: friendly throat-clearing at the top of a page ("Welcome to your dashboard! We're so excited to help you…"). If you can hear a little voice saying *blah blah blah*, delete it.
- **Instructions**: the goal is to make them unnecessary. Long instructions are a symptom of a confusing design.

## Why it works

People scan, so extra words don't just go unread: they bury the useful words and make the page look like work. Cutting noise makes the important things more visible without changing them.

## When it doesn't apply

Some words carry real weight: legal disclosures, safety warnings, the one sentence that explains a consequence. Keep those, short and in plain language. A community's identity and lore matter too. Just don't put them between a willing visitor and the action they came for.

## Example

**Before (empty state):** "You don't have any projects yet. Projects are a powerful way to organize your work and collaborate with your team across multiple workflows."

**After:** "No projects yet." A *Create project* button, and a small preview of a finished project so people can see what they're making.

Quick test: delete every sentence that starts with "Welcome", "Please note" or "In order to", and see what breaks.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*, chapter on omitting needless words (third law).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 4.

## Related

- [Do the math for the user](do-the-math-for-users.md)
- [Design for a three-second, half-attentive visitor](../usability/three-second-visitor.md)
