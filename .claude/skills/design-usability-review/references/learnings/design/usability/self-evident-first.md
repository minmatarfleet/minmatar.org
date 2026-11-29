---
id: design/usability/self-evident-first
title: Make screens self-evident; self-explanatory at minimum
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Make screens self-evident; self-explanatory at minimum

> **Rule:** Aim for screens a first-time visitor understands at a glance; if that is impossible, a moment's thought must make them clear, and anything that needs more is a bug.

Every moment someone spends wondering (is this clickable? is "Workspaces" the same as "Teams"? did that save?) is a small tax on their attention, and those taxes add up. Steve Krug's first law of usability, *don't make me think*, sets a two-level bar. The ideal is **self-evident**: you look and you get it. The fallback is **self-explanatory**: a second of thought makes it clear.

The most common cause of failure is vocabulary. Teams invent words in tickets, schemas and meetings, and those words leak into the interface. They feel obvious to the people who coined them and mean nothing to everyone else.

## Why it works

People don't come to your product to admire it. They come to get something done. Confusion costs more than time: it makes people feel stupid, and they blame themselves or leave. A screen that needs no thought also needs no help text, onboarding tour or support ticket.

## When it doesn't apply

Expert tools used all day (an IDE, a trading terminal) can trade some self-evidence for speed and density, because their users learn them deeply. Even then, the first encounter should be self-explanatory.

## Example

**Before:** a settings section titled "Provisioning" with toggles named "JIT", "SCIM" and "Domain capture".

**After:** a section titled "How do people join your team?" with three plain options: *invite only*, *anyone with a company email address*, *automatically from your sign-in provider*. The technical term sits in small grey text under each option, for the admin who searches the docs for it.

## Go deeper

- Original idea: Steve Krug, *Don't Make Me Think*, chapter 1 (the first law of usability).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 1.

## Related

- [Use the user's vocabulary, not the system's](users-vocabulary.md)
- [Design for a three-second, half-attentive visitor](three-second-visitor.md)
