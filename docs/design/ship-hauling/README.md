# Ship hauling by capital: what changed, and how it is built up

Status: approved design, built ([#3883](https://github.com/minmatarfleet/minmatar.org/issues/3883), [how it works](../../freight/ships.md)). The screens are the images in this folder. Sizes are measured on the boards,
in pixels: use the nearest token, not the number. Every pilot, route, date and amount is made up.

**Built differently:** "Who can see it", the setting in the settings image, has no "Everyone in the alliance" choice, and it lists
characters, added by name as on a campaign's roles (BearThatCares, Dec 24, 2026): see "Who can see it" in the page linked above.

Freight gets a **Ships** tab. Capital pilots offer a run, pilots book room on it for their fitted doctrine ships, and limits cap how
much one person can hold until it is delivered. A setting decides who can see it.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Who can use it | Everyone in the alliance | Only pilots we add, until it is opened to everyone | Asked for at sign-off: a new service that handles other people's ships is tried by a few first |
| After booking | The booking, with the whole picker again under it | The booking and "Move more ships" | The picker repeated what the pilot had just done |
| Ship cards | Four in a row, long names cut off | Three in a row, every name in full | "Apocalypse Navy Issue" didn't fit |
| "Offer to haul" | A button beside the page title | A link under the haulers | It is for a few pilots, and it is where a missing hauler is noticed |
| Contract steps | A "Copy all" button | Copy on each field | EVE's contract window takes one field at a time |

The last four were changed before the first share.

## Structure

**Pick.** The calculator's layout: numbered cards on the left, "Your haul" on the right. Card 1 is your ships and the route, card 2 is
the haulers with the day they leave and how many ships they have delivered. The time and the route are never shown.

**Booked.** One card with the ships and four steps: contract sent, the hauler has them, the day it leaves, accept at the destination.
The title says what to do or what is wrong ("Your ships are 2 days late").

**The run.** What the hauler carries against their limit, the ship bay, what they earn, then one row for each pilot. A row opens to the
contract to send back, or to what is wrong with the one received.

**Freight settings, Ship haulers.** Who can see Ships, how much is on the way, offers to check, and the haulers with their limits.
The program's limits and the fee are in a dialog.

**Who can see it.** Two choices, "Only pilots you add" and "Everyone in the alliance". The first shows a search box and the pilots, each
with a cross. It is a shared part: the title is "Who can see" and the feature's name, on that feature's own settings page.

**Phone.** The same parts in a different structure:

| Desktop | Phone |
| --- | --- |
| Ship cards with pictures | Rows with the tick box on the right |
| "Your haul" beside the steps | Only the total and the button, fixed at the bottom |
| Steps in a line | Steps in a column |
| Dialogs in the middle | Sheets from the bottom |
| Three boxes of totals on a run | One card with three lines |
| Pilots who can see it, three in a row | One row each |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Inside a card | 24 | 16 |
| Between cards | 20 | 16 |
| Side column | 384, as on the calculator | None |
| Row height | 68 to 76 | 60 to 70 |

- Done is a gold tick, not green. `--fleet-red` text is for "Don't accept" and late.
- One red button on each screen. Decline, Check and Save on a row are grey.

## What the game doesn't allow

- Couriers only take packaged ships and ship bays only take assembled ones, so these are item exchange contracts. Those have no
  collateral: the limits stop bookings and flag problems, and can't return a stolen ship.
- ESI doesn't give a contracted ship's name, so a contract is matched by pilot, hull, hauler and description.

## What the site has to build on, and what it lacks

- **Settings and their history:** `FreightSettings`, `FreightChangeLog`, and the settings page at `/market/freight/routes/`.
- **Contracts and what is in them:** `EveCharacterContract` and `EveCharacterContractItem`, with the pilot's or hauler's contract access.
- **Ships and where they are:** `EveCharacterAsset`. It has no fitted modules, so the value is the doctrine fit's price at first.
- **Missing:** offers, bookings, haulers with limits, and the shared setting for who can see a feature. The site has none.
