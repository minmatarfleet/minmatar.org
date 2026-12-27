---
name: usability-review
description: >-
  Usability review for website changes pilots see (frontend/app/src: pages,
  partials, components, copy in ui.ts, styles). Run it on the same final diff
  as frontend-review, at 390px and desktop width, and paste its Result block
  into the pull request's "Usability review" section. Use when asked to
  review a screen or flow for usability, cut the words on a page, or fill in
  the PR template's usability review.
---

# Usability review

`frontend-review` checks how the site is built. This one asks whether it is easy to use: whether a glancing pilot
gets the point, whether the words could be halved, whether a destructive action names its consequence. The
conventions ratchets catch fixed patterns ("An error occurred", `hx-confirm`, long leads); most of this needs
judgment. The pull request template asks for its Result block, and `scripts/check_pull_request.py` fails a pull
request that changes `frontend/app/src/` without it.

The rules are in `docs/frontend-design.md`, "Usability" (word budgets, one primary action, consequences before
commit, never ask what we know). This skill is the checklist; when they disagree, the doc wins. What reviewers
keep asking for is in `docs/design/design-process-learnings.md`, "Before you share a board": check each screen against
that list too.

## 1. Scope

```bash
git fetch origin main
git diff --stat origin/main...HEAD -- frontend/app/src
```

List every page, partial and dialog the diff changes, and every `ui.ts` string it adds or changes. Open each screen
in the browser (`npm run dev`, or the Features story) at 390px and at desktop width, as the pilot who uses it.

## 2. For each screen

1. **Three seconds:** what must a pilot glancing at this get? Is it in the heading, the primary button or the first
   words of a line? Write it down as one line; it goes in the result.
2. **Words:** cut sentences that explain the UI, open with "Welcome", or repeat a label. Check each string against
   the word budgets (page lead 15 words, hint 12, button 1–4 naming the result, confirmation and error 20, empty
   state 6 plus one action). Then try cutting half of what is left.
3. **Hierarchy:** one primary action, and it doesn't move, rotate or depend on hover. Squint: is the boldest thing
   what the pilot needs most? Destructive actions never share the primary's colour.
4. **Consequences:** anything that moves ISK, roles, access or data names the target and amount, and is undoable or
   asks first: `DestructiveConfirm` for destructive actions, a labelled `ConfirmDialog` otherwise (never `hx-confirm`
   or a bare Yes/No).
5. **Forms:** is any field answerable from ESI, Discord or the account? Pre-fill it or remove it. Validate when the
   pilot leaves a field, with the message next to it.
6. **Orientation:** opened cold from a Discord link, does the page say what it is, which pilot you act as, and what
   you can do?
7. **Feedback:** does synced data (anything from ESI) show its age? Do slow actions say what happens next? Do times
   show local, EVE and a countdown?
8. **Errors:** does each new error say what happened and how to fix it, in pilot words ("Log in with EVE again",
   not "Fix ESI token")?
9. **Covers:** a new or changed cover has one clear subject on the right and dark on the left for the title, with no
   screenshot or small text, and says its topic with the name hidden. The build measures only its color and brightness
   (Foundations › Covers).

## 3. Fix, then report

Fix what you can in the same pull request. Count the words of each string you added or changed, before and after.
Then write the result for the pull request's "Usability review" section:

```text
Usability review (usability-review skill) on <short sha>:
- Three-second line: <one per screen>
- Fixed: <one line per finding, or "nothing found">
- Open: <one line per finding left, with why, or "none">
- Words: <strings added or changed, total words before → after>
```

A screen whose three-second line you can't write, or a destructive action that doesn't name its consequence, is
not ready: say so in the result rather than ticking the box.
