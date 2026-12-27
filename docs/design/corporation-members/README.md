# Corporation Members tab: what changes, and what it builds on

Status: approved design, not built yet ([#4066](https://github.com/minmatarfleet/minmatar.org/issues/4066)). The screens are the images in this folder. The pilots, their
faces and all figures are made up, so don't use them to check a build.

A director opens this tab to see who is flying, who has gone quiet and who needs something done, and then acts on them.

## What is wrong today

The table is wider than its page on purpose: `#corporation-panel-members` has a negative `margin-inline` from 80rem. It has up to nine
columns under two rows of chips, and an opened pilot is six loose cards. On a phone the name loses its room to the number.

## Where everything went

| Today | New place |
| --- | --- |
| Checkbox, fleets with weekly bars, kills, last fleet | The row |
| Status, time in corp, timezone, voice | The opened pilot, plus the sort and the Filters button |
| Trial bar met, Not linked, Re-add, Negative standing, No mining access chips | Needs attention, one group each |
| Bulk status form | The bottom bar, with Copy names and Export CSV |
| Comparison, ships, kills, characters, history, tribes | The opened pilot, in three columns |
| Put on leave, Make alumni, Copy name, zKillboard | The foot of the opened pilot |
| Weekly chart | Gone: the row has the same bars. Phones don't show them |

## Structure

- **Chips:** Everyone, Flying, Gone quiet, New, Needs attention. **Filters:** timezone, status, sort, order. Headings still sort.
- **The third column follows the sort.** Drawn for voice. Status, time in corp and timezone work the same way.
- **One line under the name** only when notable: trial bar met, re-add, no site account, no EVE login, on trial, on leave.
- **Ticking anyone** opens the bottom bar. A button is dimmed when it fits nobody ticked. The confirm names who changes and counts who won't.
- **Needs attention** shows five a group, then "Show all". Empty groups are hidden. Promote on a row hides while anyone is ticked.
- **Mining corporations:** mined, buyback with contracts, last mined.

## What changed while designing it

| Round | Change | Why |
| --- | --- | --- |
| 1 | A short row, the rest behind a tap, and picking behind a "Pick pilots" link | The list was too wide and too full |
| 2 | Checkboxes and an action bar in view | Acting on several pilots is a main job of this page |
| 3 | The filter, kill split, standings, access and actions that round 1 had dropped came back | A simpler page still does everything the old one did |
| 4 | The opened pilot got a strip and three columns with headings | It read as one loose block |
| 5 | Live colored segments and timezone labels, columns lined up with the row, tenure as a duration | Those parts of the old page were liked |
| 6 | Every number covers 90 days | 30 and 90 days sat side by side |

## Sizes and style

| Element | Desktop | Phone |
| --- | --- | --- |
| List | The 72rem column | 16 from each edge |
| Row | 72 high, 72 to the portrait. Columns 40, rest, 240, 112, 176, 16, with 24 between | Portrait, name, one number, last fleet under it |
| Opened pilot | A strip of four, then columns of 488 and two equal ones. They start on the portrait and on the fleets column | The strip as four lines, then sections that fold. Only the comparison is open |
| Detail row | 40 high | 40 high |
| Filters, confirm | Dropdown, pop-up | Drawer from the bottom edge |

- Red is for the one main action: Promote on an opened trial, and the button in a confirm. The bar's buttons are grey.
- Comparison words and segments keep the live colors: green above, yellow average, orange below.
- Tenure reads "2 yr 4 mo 6 d", with the date on hover. The date is also under History, so phones have it.

## What the site has to build on, and what it lacks

- `corporation_members_table_component.astro` and `corporation_member_insights_component.astro` hold the data, and
  `helpers/corporations/detail.ts` the views, sorts and attention groups.
- `TierScale`, `TimezoneTags`, `TrialProgressBar`, `FilterChip` and `DialogButton` are used as they are.
- `CorporationMemberBulkActions` moves into the bottom bar of [page-layouts](../page-layouts/README.md). Phone drawers are in
  [phone-drawers](../phone-drawers/README.md).
- **The comparison covers 30 days** and has to cover 90.
- **Alumni has no bulk action**, so it stays one pilot at a time.
- **Not drawn:** a corporation with both combat and mining as its focus, and someone who can't see alts (they get the count only).
