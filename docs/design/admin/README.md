# Admin: what changed, and how it is built up

Status: approved and built ([#3844](https://github.com/minmatarfleet/minmatar.org/issues/3844)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number. The pilots,
changes, routes, rates and percentages are made up.

Built so far: the page, its list, every settings screen inside it, the search, and Changes with Undo
([settings-changes.md](../../architecture/settings-changes.md)), To approve and the Assistants switches
([assistant-actions.md](../../architecture/assistant-actions.md)). The Freight, Buyback
and Requirements layouts are built too: a freight lane is one row, the buyback numbers change in place with what they mean in
ISK, and a requirement is one row that opens. "Ask Claude" is on Freight, SRP amounts, Doctrines, Orders and prices, Guides, Skillsets,
Campaigns, Help tickets, and the requirements of a corporation or tribe group (`frontend/app/src/helpers/admin_ask.ts`). It shows
only while the assistant tool behind it works for that person, so a superuser first turns the area's "Changes" on
([agent-pilot-sign-in.md](../../auth/agent-pilot-sign-in.md#tools-that-change-something)). Onboarding gets it once it
has a tool. Buyback's Stations and Coordinators open in place, as in `buyback-rows.webp` (approved on Dec 27, 2026): every button
saves right away, and Changes names what came and went. The "Contract text" row on the boards is left out: nothing says what it
was for, the pilot's contract steps say to leave the description blank, and the only text stored for buyback
(`EveBuybackSettings.leading_text`) shows on no page.

## What we found first

Most of the 24 settings screens work well enough once they are open. The trouble is reaching them: they are tiles at the foot of
Tasks › Settings, and other settings are on corporation, tribe group and campaign pages. So the design moves the screens into
one place and changes only a few of them.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Asking Claude | A flow of its own, with nothing on the settings pages | A line at the top of the pages where asking is quicker | Nobody would know it was possible |
| That line | A card with a heading, a filled-in field, two suggested requests and a button | One line: the Claude logo, a field with an example as its hint, and the button | It was too much for one action |
| On a phone | A card with the example and a button | One button | The same |
| Before it is connected | A different card, with a second link for ChatGPT or Gemini | The same line, with "Connect Claude" on the button | `/mcp/` already explains every app |
| What Claude may do | Every change it can take back applies at once | Each action either applies right away or waits for the area's chief, and superusers choose which | A freight rate affects every pilot at once. Accepting two applicants is the chief's own call |
| A change that waits | A page to confirm one change | One request for each area, with every change listed, approved with one button | Seven rates are one decision |
| Main button on those pages | Add route, Add requirement | Open in Claude. Adding by hand is grey | One main action, and it is the one we want people to use |

## Structure

**Desktop.** The site's sidebar has a gear at its foot, above the clock, for people who manage something. The page has the title and
the search on one line, then the list of areas on the left and the open screen on the right. The open area shows its screens
under it. Changes is last, under a line.

**One corporation or one tribe group.** The list starts with the things the person runs, by logo and name, in place of the ten
areas. With so few screens there is no search.

**Asking Claude.** The actions that need no approval are done at once, and the answer says so. The rest are read back as
one list for each area, with the chiefs who will decide. Nothing is sent until the pilot agrees.

**To approve.** First in the left list, above the areas, with the number waiting. It shows only when something waits for this
person. Each request opens on its own page: who asked, every change from and to with a tick box, then Approve and Turn down.
The button counts what is ticked. A change that isn't a number, such as a new chief, says what it allows instead. The chief also
gets one Discord message for each request, with a button to that page.

**Assistants.** Under Site, for superusers. Every action by area, with one switch: Needs approval. When it is on, the line under
the name says who approves. An action without a switch gets one when three of its changes were undone in a day. The closed areas show how many of their actions need approval.

**Changes.** A change made through an assistant names both people: who asked, and who approved.

**Phone.** The same parts, not the desktop stacked:

| Desktop | Phone |
| --- | --- |
| Gear in the sidebar | Admin in the menu, beside Help and Tasks |
| List and screen side by side | The list is a page. Areas open in place, arrow on the left, and a screen has its own page with a way back |
| Ask Claude: a field and a button | One button |
| Routes: four columns | Route, and the price in both directions |
| Eight freight tabs | Three, then More |
| Edit and Undo on each row | Tap the row to open it, with the buttons inside |
| Approve and Turn down under the list | The same two buttons at the foot of the screen |
| Save bar under the fields | Save bar at the foot of the screen |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Page edge | Unchanged | 16 |
| Left list | 240 wide, then a gap of 40 | |
| Area row, screen row | 44, 38 high | 52, 48 high |
| Ask Claude | 52 high, 16 to the tabs under it | 48 high, 12 under it |
| Table row | 48 | 52 |
| Change row | 60 | 64 |
| Waiting request, row | 68 | 72 |
| Change in a request, row | 50, tick box 24 | 52 |
| Switch | 52 by 28, in a row of 52 | The same, in a row of 56 |

- The Ask Claude field is the card colour with one thin border, and the red button fills its right end with no gap.
- The Claude logo keeps its own orange on the dark field, and takes the button's text colour on the red one.
- A changed field gets a gold border. The save bar gives the old and new value, then what it means in ISK.
- The open row in the left list is a light fill, with white text. No bar at its side.

## What the site has to build on, and what it lacks

- **Screens and access:** `backend/manage_hub/screens.py` and `frontend/app/src/json/manage_screens.json` list the screens, their
  groups and who may open each. The areas here are a new grouping, and corporation, tribe group and campaign settings have to join.
- **Layout:** `SettingsLayout`, `SettingsGroup`, `SettingRow` and `SaveBar`. `SettingsLayout` has one level of links on the left. This
  needs two.
- **Changes:** freight (`FreightChangeLog`), tribes (`TribeConfigChange`), industry (`industry/models/manage_audit.py`) and fittings
  (`docs/fittings.md`) each keep a log in their own form. The rest keep none, and there is no shared Undo.
- **Search:** `manage_hub/search.py` finds names for pickers. Nothing searches the settings or their values.
- **Approving:** fitting and doctrine changes have a request that a person approves (`EveFittingChangeRequest`,
  `EveDoctrineChangeRequest`), one object at a time. Nothing holds several changes, or a change to a setting.
- **Assistants:** `agent_access/` checks the pilot's rights on every call. It has tools to propose doctrine and fitting changes, and
  none for settings.
