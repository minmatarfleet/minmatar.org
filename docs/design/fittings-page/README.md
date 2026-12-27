# Fittings page: what changed, and how it is built up

Status: approved design, not built yet ([#3802](https://github.com/minmatarfleet/minmatar.org/issues/3802)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

The list's tabs, cards and Download were changed later: see [fittings-cards-and-tabs](../fittings-cards-and-tabs/README.md).
The page and viewer for one fit were redesigned: see [fitting-detail-view](../fitting-detail-view/README.md).

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Choosing an area | Picture tiles on every visit | Tiles on the first visit only. After that, tabs open on the last pick | It is a question to ask once |
| New player fits | A blue highlight and a key above the list | The site's 2px `--green` outline with "New player friendly" set into its top left, no key | The site already had this |
| Order of fits | As the data came | New player friendly, then tech 1, then the rest | New pilots see what they can fly first |
| Buttons on a card | Copy, then Copy and Share | One: View | Copy and Share belong to the fit, not the list |
| Opening a fit | A page of its own | A viewer over the list. A shared link opens the full page | Back returns to the same place |
| CPU and powergrid | Used, total and left on every line | "It fits" or "It doesn't fit", a bar each, and only the overage ("16.5 over") | The rest changed no decision |
| Missing skills | A list at the bottom of the card | "Show missing skills", closed, right under the bars | The fix sits beside the problem |
| Cargo and refits | Blocks of text | Two closed rows with a count | Few pilots need them |
| The red button | Always Copy | "Copy with swaps" when it doesn't fit, and Copy turns grey | Red is the thing that works |
| A fit's own page | Green outline there too | No outline | It tells items in a list apart, and here there is one |

## Structure

**Browse, desktop.** Title with a 320 search on its right, area tabs, ship size chips, then the fits. One 1124 column holds
all four, so their edges line up.

- Fits are three equal columns, 8 apart, with 14 between rows so an outline's label never touches the card above.
- A card is one 88 row: square ship render filling the height, name over style, View at the right. No border or badge.
- Area tabs and size chips look different on purpose: tabs change what the list is about, chips narrow it.

**One fit, desktop.** Two columns: modules on the left, which take the room, and the answers on the right, in a fixed column
(440 in the viewer, 460 on the page). The right column goes in the order a pilot asks: does it fit, can I buy it, who flies it.

- Modules are grouped by slot, the slot name in its own 84 column, with 40 icons. A line separates groups, not modules.
- Panels are a flat fill 12 apart, with no border. Lines are only used inside them.

**Phone.** The same parts in a different structure, not the desktop stacked:

| Desktop | Phone |
| --- | --- |
| Filled cards with View on each | Plain rows, at least 76 high, 52 picture, a line between, an arrow. The whole row opens |
| An outline and a label on each new player fit | One outline and one label around all of them |
| Ship size chips | One dropdown |
| Search box | An icon beside the title |
| Panels in a right column | Tabs: Fitting, Skill plan, Buy, Pilots |
| Viewer over the list | Full screen, with "Fittings" at the top left to go back and Share at the top right |
| Copy in the header | A bar at the bottom. When it doesn't fit, "Copy with swaps" gets two thirds and Copy one third |
| 40 module icons | 32, never none |

## Style

| Element | Look |
| --- | --- |
| Headings, panel titles, slot names | Heading font. Slot names in `--fleet-yellow`, titles in `--highlight` |
| A fit's name, then its style | White at weight 600, then `--fleet-yellow` one step smaller. Two levels, no third |
| Selected tab | White with a 3px `--fleet-red` line. The others are `--fleet-yellow` |
| Selected chip | `--fleet-yellow` border over a light tint of it |
| Main button | `--fleet-red`, one per view. Everything else is the dark button with a faint border |
| Over the limit | `--fleet-red-text`, on the number and the end of the bar only |
| Tap targets | At least 44, and 48 for buttons with words |

Green is not "our side" here. It is only the existing new player outline.

## What the site has to build on, and what it lacks

- **Viewer:** `FittingView` already opens a fit over a page, closes on Back and fills the screen on a phone. It is 56rem wide
  (896). Two columns need about 1060.
- **Outline label:** `ShipOutlineLabel` has the look, but it only knows doctrine labels (Primary, Secondary, Academy). It needs
  one for new player friendly.
- **Area tabs:** use `SectionTabs`. On a phone the boards let the tabs run off the edge, while `SectionTabs` puts the ones that
  don't fit under "More".
- **Does it fit:** `backend/fittings/helpers/fit_check.py` checks CPU and powergrid with every skill at V. Using the pilot's own
  skills is new work.
- **Swaps:** few module substitutions are recorded, so a swap has to be worked out, mostly from compact modules.
- **For sale:** the market contracts response has stock by location but no price.
- **Deployment station:** `/stagings` only gives it to members, so the signed-out page leaves the row out.
- **Areas and styles:** fits have no Solo tag, and nothing is tagged Industry. Someone has to sort them first.
