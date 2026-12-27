# Idle assets: what it is, who sees what, and how it is built up

Status: approved design ([#3880](https://github.com/minmatarfleet/minmatar.org/issues/3880)). All of it is built, hidden
([idle-assets.md](../../idle-assets.md)). The screens are the images in this folder. Every pilot, portrait,
place that holds ships, count, price and offer in them is made up: none of it is our real fleet. Sizes are in pixels: use the nearest token,
not the number.

Pilots own ships and fitting items that nobody uses, spread over many stations. The design shows each pilot their own, lets a few trusted people ask
pilots to move or sell theirs, and lets haulers buy what is left and sell it in Jita.

## Structure

| Page | Who | What it does |
| --- | --- | --- |
| Assets > Mine | The pilot | Every ship over all of their characters, with what somebody waits for: an ask, items our orders need, a freighter pilot's offer |
| Assets > Corporation | CEO and directors | Every ship of their members, by pilot |
| Assets > Alliance | Executors | Every ship of the alliance, by corporation; a search lists the pilots |
| Assets > gear | Superusers | Who the executors are |
| Freight > Exports | Freighter pilots | Station totals without names, make an offer, then collect and sell |

The Assets pages were redesigned on 2026-12-24 (`mine.webp`, `wrong-place.webp`, `corporation.webp`, `alliance.webp`, `alliance-ship.webp` and
`assets-phones.webp`): the first design (`pilots.webp`, `organizers.webp`) showed only idle ships, and it was hard to tell what each one was and whose. Now every tab is the same list, and an idle ship
says why. It replaces Idle and Everything; the freighter pilots' pages stay as they were. Ships only for now: items come later.

On 2026-12-26 BearThatCares found the subheaders and extra lines clunky. Differences from those images since then (`mine-cleaned-up.webp`): the
total is a first tile, "All ships", instead of a heading, and a tile shows only ISK ("the ship count isn't relevant"); no "idle ships, by reason" line and no explanation in each tile; a name stands
above the tiles only inside one corporation; the tables under the list have their name as the first column's. The tabs to group by character, place
or ship are gone, because one search covers all of them. Don't bring these back.

An executor's ask arrives as a Discord message and on Mine, with three answers: move it, sell it, keep it. A pilot who accepts a hauler's
offer gets every value to copy into the contract.

**Phone.** The tiles are two to a row, and lines are closed with an arrow. Tables keep the name, one number and a short second line.

## Hidden until we say so

It ships without a way in: no menu entry, no tab on a live page, no link from another page, no Discord message, no search listing. A feature with nobody
on it decides who can open it, so for now only superusers can. A hidden address isn't protection: the server still checks every request.

## Who sees what

Where our capitals sit is the most sensitive thing on the site. These rules are part of the design.

- **The server decides.** Each endpoint returns only what that person may see. The page never receives the rest and hides it.
- **New features of their own.** Freighter pilots get one, with nobody on it at first. Executors are a list. Directors get their own corporation only.
- **Current members only.** Someone who leaves the corporation or the alliance, goes on leave or loses the role stops seeing it on the next
  request. A pilot who leaves disappears from the lists.
- **Supercarriers and titans** are left out for everyone but the owner, from the totals too.
- **Pilots can keep theirs private.** Executors, directors and haulers then see nothing of theirs, and totals don't count it.
- **Station totals can't point at a person.** At least five pilots, rounded, NPC stations only, no capitals, nothing at the current staging or deployment.
- **A hauler learns a name only when that pilot says yes**, and then only what that pilot ticked.
- **Discord never says where a ship is.** The message says "staging" and "Keep it there". The place is on the site.
- **Every look and ask is recorded:** who opened whose assets, who asked, who was made an executor.

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Tabs to content | 30 | 23 |
| Between sections | 32 | 28 |
| Row height | 64 | 56 |
| Ship pictures | Four cards in a row | 72 by 54 in a row |

One red button on each screen. Every other button is grey.

## What the site has to build on, and what it lacks

- **Ships:** `EveCharacterAsset` holds ships only, in hangars only. It is rewritten at every sync, so nothing says how long a ship has been
  there. The pages use when a hull was last in one of our fleets, on a kill or lost instead.
- **Items:** `CharacterStock` holds them at build locations only. Corporation hangars aren't read.
- **Messages:** `notify_user`, which has the preferences, rate limit and delivery record.
- **Moving a ship:** Send by freight opens the freight calculator. Plan the jump needs the jump planner, which isn't built.
- **Tabs, table and pictures:** `SectionTabs`, `PageHeading`, `EmptyState`, `Button`.
- **Asset safety:** the owner has to free a wrap in game, for 15% of its value, before anything in it can be sold.
