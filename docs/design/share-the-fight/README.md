# Share the fight: what changed, and how it is built up

Status: approved and built ([#3809](https://github.com/minmatarfleet/minmatar.org/issues/3809); how it works is in
[share-the-fight.md](../../fleets/share-the-fight.md)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Reward | Extra SRP for each video, log and screenshot, with a balance, rules and a review queue | None. Every fleet just asks | Try the ask on its own first |
| Rules for a good video | Pass or fail, checked by a reviewer | Four short tips on the form | With no reward there is nothing to judge |
| Where the ask sits | A row of three picture cards inside Overview | One card above the tabs | It is a call to action, not part of the summary |
| The card itself | Three separate cards, then a banner with three buttons | One card divided into three pictures | The buttons were ugly, and the pictures were the part people liked |
| After sharing | The cards stayed, with ticks | A tick for each, and the card goes away after all three | A finished ask is in the way |
| What was shared | Under the cards in Overview | A Media tab that appears with the first item | It is content of its own, and an empty tab helps no one |
| Before the fleet | "Capture the fight" with nothing on how to do it | It opens a guide to recording and one to screenshots | Most pilots have never set up a recorder |
| Combat log before the fleet | A third card with nothing to click | Left out | EVE saves it by itself |

## Structure

**The card.** A flat panel the full width of the column (1152), 14 under the box above it. A heading row, then the pictures
side by side and edge to edge, with one line between them. It goes after the fleet's facts and the lost ship card, and before
the tabs, so it shows whichever tab is open.

- A picture is 176 high on desktop. Under it: the name, one short line, and an arrow. The whole third is the link.
- Before the fleet it has two pictures, and the recording notice sits at the right of the heading.
- The lost ship card has the only red button. This card has none, so the two never compete.

**The states.** Nothing shared, some shared (the arrow becomes a tick and the line says "Shared"), all shared (no card).
The Media tab depends on the fleet, and the ticks depend on the pilot.

**Media tab.** Videos, then screenshots, then one row for combat logs. "Add yours" is a quiet link beside each heading.

**Phone.** The same card with pictures 92 high and only the name under each, so three fit across and the tabs stay on the
first screen. The page has no tabs before the fleet, and the card goes under the briefing. Combat logs are on the PC, so the
form offers to send the link by Discord instead.

## Style

| Element | Look |
| --- | --- |
| Card heading | Heading font, white, 32 (24 on a phone) |
| Name, then its line | White at weight 600, then `--fleet-yellow` one step smaller |
| Pictures | One brightness across the set, with a play icon on the video only |
| Tick | `--fleet-yellow`, never green |
| Forms | A modal on desktop, a sheet from the bottom on a phone, with one red button that counts what it sends ("Share 3 screenshots") |

## What the site has to build on, and what it lacks

- **Combat logs:** `backend/combatlog` already attaches a log to a fleet, and `FleetCombatLogTable` lists them. Only the pilot,
  the FC and the SRP team can read one. Sending several at once is new.
- **Screenshots:** `backend/publishing` takes uploads for our own channels, from chosen members, with approval. Fleet screenshots
  are from anyone in the fleet with no approval, so they are a separate thing that can use the same storage.
- **Videos:** `YTVideoWidget` plays a YouTube video. Storing links for a fleet and checking that one opens are new.
- **Guides:** `/guides/` has the page layout for "Record a fight".
- **Tabs:** use `SectionTabs`, with Media left out until there is something in it.
- **Lost ship card:** designed in [#3788](https://github.com/minmatarfleet/minmatar.org/issues/3788). Build that one first, or
  leave its place empty.
