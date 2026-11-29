---
name: design-interface-copy
description: Write and edit interface text (headings, labels, buttons, empty states, helper text and error messages) so it is short, uses the user's own words, and does the work for the reader. Use when writing or reviewing UI copy, naming screens, navigation or settings, writing error or empty-state messages, or when a screen feels wordy, jargon-heavy or needs instructions to be understood.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "design/copy/actionable-error-messages, design/copy/cut-happy-talk, design/copy/do-the-math-for-users, design/copy/labels-last-resort, design/usability/users-vocabulary"
  updated: "2026-11-28"
---

# Interface Copy

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

Interface text is read in passing by people who are scanning. Every word either helps them act or gets in the way.

## When to apply

- Writing or reviewing any text that appears in a UI.
- Naming screens, navigation items, settings, options or features.
- A screen relies on instructions, or users misread what something means.
- **Not** for long-form content people choose to read (docs, articles): normal writing guidance applies there.

## Principles

1. **Use the user's vocabulary.** Name things the way users would say them out loud, not with schema, code or org-chart names. When a technical term matters, show the plain word first and the term second.
2. **Cut happy talk and instructions.** Delete welcome paragraphs and anything starting with "Please note" or "In order to". If something needs instructions, the design is the problem, so fix the design.
3. **Front-load the words that matter.** Put the key word first in headings, labels and buttons. Scanners read the first two or three words.
4. **Do the math for the user.** Turn rules into answers: a date, a total, a deadline. Keep the rule one click away for those who want it.
5. **Labels are a last resort.** If the format already says what a value is, drop the label or make it quiet ("$142.50 available", "487 members").
6. **Errors say what happened and how to fix it**, in plain language and in the user's terms, never as a bare code or a vague blame.
7. **Buttons say what they do.** Use a verb, plus an object if needed: "Delete project", not "OK".

## Process

1. Identify the one thing each piece of text must achieve. Most need just one: name, explain or prompt.
2. Draft, then cut by about half. Remove happy talk, hedges, duplicated meaning and anything the layout already shows.
3. Replace internal terms with user terms. Check each noun: would a user say it?
4. Replace explained rules with computed answers wherever the system knows the inputs.
5. For each error state, write what happened and the next step. Check the message doesn't leak sensitive details.
6. Read it as a scanner: headings and first words only. Does the meaning survive?

## Checklist

- [ ] No welcome text, "Please note" or instructions that a better design would make unnecessary.
- [ ] Every noun is one the user would use.
- [ ] Headings and buttons lead with the important word, and buttons are verbs.
- [ ] Rules that imply arithmetic show the result instead.
- [ ] Labels are omitted or quiet wherever the value explains itself.
- [ ] Every error message says what went wrong and what to do next.

## Examples

| Before | After |
|---|---|
| "Welcome to your Projects hub! Here you can manage all of your projects." | *(delete it; the page title already says Projects)* |
| "Orders must be placed at least 3 business days before delivery." | "Order by Thu, Mar 27 to get it Tue, Apr 1." |
| "Error 4012" | "This card is frozen. Unfreeze it to use it." |
| "Status: Active" | A green *Active* badge |
