---
name: design-usability-review
description: Review a screen, flow, mockup or UI change for usability problems, using Krug's "don't make me think" standard, Hick's, Fitts's and Jakob's laws, recognition over recall, the trunk test and Norman's mapping and feedback. Use when designing or reviewing any user interface, critiquing a mockup or screenshot, reviewing a pull request that changes UI, or when users report confusion, hesitation or getting lost.
license: MIT
metadata:
  version: "0.1.0"
  learnings: "design/interaction/feedback-for-slow-actions, design/interaction/unambiguous-mapping, design/navigation/strong-current-location, design/navigation/title-matches-link, design/navigation/trunk-test, design/usability/count-hesitations, design/usability/fewer-unequal-choices, design/usability/follow-familiar-conventions, design/usability/perpetual-intermediates, design/usability/recognition-over-recall, design/usability/self-evident-first, design/usability/size-targets-by-importance, design/usability/three-second-visitor, design/usability/users-vocabulary"
  updated: "2026-11-28"
---

# Usability Review

> **Project overlay:** If a `PROJECT.md` file exists in this skill's folder, read it before applying this skill. It holds the consuming repository's own conventions and learnings. Where it conflicts with this base skill, `PROJECT.md` wins.
>
> **Background:** If `references/learnings/` exists, it holds the atomic learnings behind these rules. Open one when you need its reasoning, an exception, or an example.

The standard: **nobody should have to stop and work out what something means, what a click will do, or whether they just broke something.** A review finds the places where they would.

## When to apply

- Designing a new screen or flow, or reviewing a mockup, screenshot or UI pull request.
- Users report confusion, abandoning a flow, or "can't find" problems.
- For wording, also use `design-interface-copy`; for layout emphasis, `design-visual-hierarchy`; for destructive or irreversible actions, `design-error-prevention`; for forms and sign-up, `design-forms`.

## Principles

1. **Self-evident first, self-explanatory at minimum.** If a first-timer can't get it at a glance, a moment's thought must make it clear. Anything needing more is a bug. The usual culprit is vocabulary from the schema or the team instead of the user's own words.
2. **Design for three seconds of half attention.** People scan (they read roughly a fifth of the words), take the first good-enough option, and muddle through. What they must understand belongs in the heading, the main button label, or the first words of a line.
3. **Optimize for perpetual intermediates.** The screens people return to monthly matter more than the onboarding tour. Make the common tasks obvious to someone who has forgotten where things live.
4. **Count hesitations, not clicks.** Extra steps are fine if each is a mindless, unambiguous choice. One doubtful choice costs more than three easy ones.
5. **Fewer, unequal choices.** Rank options by how often they're needed, and show the ranking (Hick's law). Big, close targets for the main action; smaller, further ones for destructive actions (Fitts's law).
6. **Follow the conventions of the apps your users already use** (Jakob's law). Deviating needs a written reason and a large gain.
7. **Recognition over recall.** Never make people carry IDs, codes or time-zone math from one place to another. Show it where it's needed.
8. **Every page orients itself.** People arrive by deep links. Each page must pass the trunk test, its heading must match the link that led there, and "you are here" must be obvious.
9. **Clear mapping and feedback.** It must be obvious what each control affects and what its states mean. Every action gets an immediate response, and slow work says what happens next and when.

## Process

1. **Name the visitor and the task.** Who arrives here, from where (often a deep link), with how much attention, and what are they trying to do?
2. **Do the three-second pass.** What would they understand in three seconds? Is that the thing they most need?
3. **Walk the task step by step.** At each step, ask: could a distracted person hesitate or get this wrong? Note each hesitation, and the principle it breaks.
4. **Run the trunk test** on every page in the flow: site, page, sections, options here, where am I, search.
5. **Audit the vocabulary.** List the nouns a user would never say out loud.
6. **Check mapping and feedback** for each control and each asynchronous action.
7. **Report findings, worst first.** For each: where, the problem in user terms, the principle, and the smallest fix that works. Separate *must fix* (blocks or misleads) from *should fix* (slows down).

## Checklist

- [ ] The most important thing on each screen is what its three-second visitor needs.
- [ ] No schema or team jargon without a plain-language equivalent shown first.
- [ ] Common tasks are visually prominent, and rare ones are grouped or tucked away.
- [ ] The main action is large and reachable; destructive actions are smaller and separated.
- [ ] No step requires remembering information from another screen.
- [ ] Every deep-linked page passes the trunk test, and its heading matches the link text.
- [ ] Every control's effect and state are unambiguous; every slow action has status feedback.
- [ ] Patterns match the conventions of the products these users already use, or the deviation is justified.

## Example finding

> **Must fix:** *Settings → "Provisioning"*. Admins looking for "how people join" won't recognize the word (self-evident-first, users-vocabulary). **Fix:** rename it "How people join your team", with the technical term as grey subtext.
