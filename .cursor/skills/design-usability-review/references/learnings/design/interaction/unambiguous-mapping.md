---
id: design/interaction/unambiguous-mapping
title: Make controls map clearly to their effects
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-usability-review]
hooks: []
updated: 2026-11-28
---

# Make controls map clearly to their effects

> **Rule:** Design every control so it's obvious what it affects and what each state means; never leave people guessing what "on" does or what a button saves.

Don Norman uses the word **mapping** for how clearly a control relates to its effect. His classic example is a stovetop where you can't tell which knob runs which burner. Screens are full of bad mappings:

- a toggle labelled "Restrictions: ON" (does on mean restricted?);
- a single Save button at the bottom of a long page that saves some sections but not others;
- a checkbox that grants a permission in one system, another, or both.

## Why it works

When the mapping is unclear, people have to experiment, and experiments on real settings have real consequences. Clear mapping lets people predict the result before they act, which is the core of feeling in control.

## When it doesn't apply

Very compact expert interfaces sometimes accept weaker mapping for density. Compensate with tooltips and clear feedback after the action.

## Example

"Restrictions: ON" becomes a labelled switch: *Allow purchases abroad* [on/off]. The label names the behavior, so the switch state means exactly that. A long settings page with one Save button becomes sections that each save on change, with a quiet "Saved" confirmation beside the section.

## Go deeper

- Original idea: Don Norman, *The Design of Everyday Things* (mapping).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 7.

## Related

- [Give clear, informative feedback, especially for slow actions](feedback-for-slow-actions.md)
- [Make clickable things unmistakably clickable](../visual-hierarchy/obvious-clickability.md)
