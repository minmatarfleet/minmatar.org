---
name: design-visual-hierarchy
description: Arrange emphasis, grouping and layout so a screen communicates what matters most before anyone reads it, applying billboard design and Refactoring UI's de-emphasis techniques. Use when a screen feels cluttered or flat, something important gets overlooked, designing dashboards, home screens, cards or lists, choosing button styles, or deciding what to make bold, large, muted or hidden.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "coding/frontend/emphasis-tokens, design/copy/labels-last-resort, design/visual-hierarchy/emphasize-by-de-emphasizing, design/visual-hierarchy/feature-before-layout, design/visual-hierarchy/obvious-clickability, design/visual-hierarchy/one-primary-action"
  updated: "2026-11-28"
---

# Visual Hierarchy

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

Design screens like billboards, readable at highway speed. A good hierarchy does the reader's analysis for them: important things are prominent, related things are grouped, and people know what a screen contains before reading a word.

## When to apply

- Laying out a new screen, dashboard, card or list.
- Something important is overlooked, or a screen feels noisy or flat.
- Choosing which actions get primary, secondary or tertiary styles.
- For the wording itself, use `design-interface-copy`. For implementing tokens and components, use `coding-frontend-ux-contracts`.

## Principles

1. **Start with a feature, not the layout.** Design one real task with real data first. The shell (nav, sidebar, header) grows from what tasks need.
2. **Decide the ranking before styling.** For each screen, name the one thing the user most needs, the two or three supporting things, and everything else.
3. **Emphasize by de-emphasizing.** When the important thing doesn't stand out, quiet the rest (grey secondary text, mute inactive items, drop backgrounds and borders) before making anything bigger or louder.
4. **Use color and weight before size.** A few text emphasis levels (primary, secondary, tertiary) and two font weights usually suffice.
5. **One primary action per view.** Other actions are visibly quieter. Three primary buttons means none.
6. **Labels are a last resort.** Let values speak, and keep labels small and grey where they're needed.
7. **Clickability is a contract.** Interactive things share a consistent signal, and static things never borrow it.
8. **Same rules, different volume.** An expressive brand can be louder overall, but the relative hierarchy follows the same rules.

## Process

1. Write the ranking: *most important → supporting → everything else*.
2. Sketch with real content, and use type weight and color to express the ranking.
3. Squint at the screen, or blur a screenshot. The boldest thing should be what the user most needs. If not, quiet what competes with it.
4. Count primary buttons. Reduce to one.
5. Check every interactive element has the clickable signal, and that no static element does.
6. Move "everything else" down, behind a link, or into a report or detail view.

## Checklist

- [ ] The squint test passes: the most prominent element is the most important one.
- [ ] At most one primary-styled action per view.
- [ ] Emphasis comes from a small set of levels, not one-off sizes and colors.
- [ ] Labels are quiet or absent where values explain themselves.
- [ ] Interactive and static elements are visually distinct.

## Example

**Before:** a home screen with twelve equally sized metric cards.

**After:** the one number this user is accountable for, large, with its trend. Three supporting numbers below in smaller type. Everything else moved to reports.
