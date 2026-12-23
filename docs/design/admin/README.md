# Admin: what changed, and how it is built up

Status: approved design, not built yet ([#3844](https://github.com/minmatarfleet/minmatar.org/issues/3844)). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number. The pilots,
changes, routes, rates and percentages are made up.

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
| Main button on those pages | Add route, Add requirement | Open in Claude. Adding by hand is grey | One main action, and it is the one we want people to use |

## Structure

**Desktop.** The site's sidebar has a gear at its foot, above the clock, for people who manage something. The page has the title and
the search on one line, then the list of areas on the left and the open screen on the right. The open area shows its screens
under it. Changes is last, under a line.

**One corporation or one tribe group.** The list starts with the things the person runs, by logo and name, in place of the ten
areas. With so few screens there is no search.

**Phone.** The same parts, not the desktop stacked:

| Desktop | Phone |
| --- | --- |
| Gear in the sidebar | Admin in the menu, beside Help and Tasks |
| List and screen side by side | The list is a page. Areas open in place, arrow on the left, and a screen has its own page with a way back |
| Ask Claude: a field and a button | One button |
| Routes: four columns | Route, and the price in both directions |
| Eight freight tabs | Three, then More |
| Edit and Undo on each row | Tap the row to open it, with the buttons inside |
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
- **Assistants:** `agent_access/` checks the pilot's rights on every call. It has tools to propose doctrine and fitting changes, and
  none for settings.
