# Fitting history: what changes, and what it builds on

Status: approved design, built for [#3993](https://github.com/minmatarfleet/minmatar.org/issues/3993) as `FittingHistory.astro` (rules in
[fittings.md](../../fittings.md), "The History tab"). The screens are the
images in this folder: the site's own pages with a prototype on top. The changes, pilots and numbers are made up.

A History tab on every fit: one row per change with the date, what changed and who changed it. A click opens the details.

The newer version is built, and wins where they differ: [fitting-viewer](../fitting-viewer/README.md).

## What changed while designing it

The first version opened every change on desktop: the note and each module swap, down the whole page. Only the phone had closed
rows. The answer was "a row of changes": date, what, who, and more details as a click. Desktop now uses the phone's idea.

## Structure

- The last tab: after Skill plan on desktop, after Pilots on phones. The fit's page and the viewer over the list share it.
- Newest first. One person's changes on one day are one row, showing the difference between the start and the end of the day.
- "What" is EVE's group name of the modules that changed, in slot order. Two names when they fit in 38 characters, then "+N".
- Every row starts closed. Opened: the note, a new name, module swaps from old to new, refits, and cargo in its own fold.
- Left out: changes to tags, other names and catalog fields only, who approved, and "Restore this version", which stays on the edit page.
- No tab for a fit that never changed. No name on a change nobody was recorded for.
- Pages for very wide screens (`pages/ships/fittings/render/`) have no tabs, so History is a fold after Cargo hold.
- Drawn for signed-in alliance pilots only. BearThatCares opened it to everyone on 2026-12-27: "it's not really opsec".

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Row | 52px high, arrow on the left | Date and pilot on the first line, "what" under them |
| Columns | Date 7rem, who 9.5rem, "what" takes the rest, so portraits line up | Pilot at the right edge |
| Swap | Old, arrow, new, with 32px icons and the count at the right edge | The new module, with "was X" under it |
| Tabs | As today | 6px on each side of a tab, so five fit in the viewer at 390px |

## What it builds on

- The change history in [fittings.md](../../fittings.md): `ChangeRevision` and `GET /api/fittings/{id}/history`, which only people who
  may propose or administer fits can call. It returns fit text, so pilots need swaps worked out by the server.
- `components/blocks/FittingDetails.astro` draws the tabs for both the page and the viewer.
- The history keeps usernames, not main characters, and starts on Apr 5, 2026.
- About 6 in 10 older changes name a person. The Django admin log can name more, matched by fit and time.
