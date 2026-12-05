---
id: design/forms/labels-above-familiar-fields
title: Put labels above fields for familiar data
domain: design
origin: source
sources: [dont-make-me-think-course]
enforce: skill
skills: [design-forms]
hooks: []
updated: 2026-11-28
---

# Put labels above fields for familiar data

> **Rule:** For fields people fill in without thinking (name, email, address), put the label above the input; use left-aligned labels only where you want people to slow down.

Wroblewski, drawing on Matteo Penzo's 2006 eye-tracking work, found top-aligned labels the fastest to complete: the eye moves straight down the form, and labels and inputs are read together. Left-aligned labels make the eye zig-zag. That slows people down, which can help with unfamiliar or high-stakes data where you want careful attention.

## Why it works

Speed comes from reducing eye movement. One vertical path through label, field, label, field is the shortest. Top-aligned labels also work on narrow mobile screens, where side-by-side labels don't fit.

## When it doesn't apply

Very long forms where vertical space is precious can use left-aligned labels to stay compact. Placeholder text inside the field is not a label: it disappears as soon as someone types.

## Example

A shipping-address form in one column, with each label directly above its input, and the right mobile keyboard for each (email keyboard for email, number pad for postal code). Autofill is supported.

## Go deeper

- Original idea: Luke Wroblewski, *Web Form Design*; Matteo Penzo's label-placement eye-tracking study (2006).
- Summarized in the [Don't Make Me Think course digest](../../../sources/dont-make-me-think-course.md), chapter 9.

## Related

- [Validate each field after it's completed](validate-after-field.md)
