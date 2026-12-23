# Corporation page and applying: what changed, and what it builds on

Status: approved design, built in [#3815](https://github.com/minmatarfleet/minmatar.org/issues/3815). The screens are the
images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number. How the
applicant's side works is in [own-application.md](../../applications/own-application.md).

**Built differently from the screens:** a typical month has two figures, without hours in voice (see
[below](#where-the-data-comes-from)), and the name keeps the size every landing page has.

The applicant, their answers, the dates and the monthly figures are made up. The other names and numbers are on the public
corporation page.

## What changes from the live page, and why

**The page**

| Part | Today | Approved | Why |
| --- | --- | --- | --- |
| Apply | A tab in the middle, and a button in the header | The last item in the tab row, with an outbound icon. It opens the application | It is an action, not a tab |
| Under the name | Alliance, founded, home | Alliance and founded | Cut in review |
| Text and vital numbers | Text on the left, three boxes on the right | Text across the page, then one strip: pilots, average tenure, kills in 90 days | Two shapes side by side looked clunky |
| Fleets in 90 days (123) | One of the three boxes | Gone | It counts alliance fleets that any member joined, and read as the corporation's own |
| Caption of When we fly | "Fleet turnout by hour, EVE time, last 90 days." | "Combat activity by hour." | Shorter. The data has to follow (see below) |
| By the numbers | Four cards, with small print under each | How we fly: ships, a typical month, fight size, roles | Says what the section answers |
| Fleet regulars | Share of pilots by number of fleets | A typical pilot's month: fleets, kills, hours in voice | A visitor can compare it with their own month |
| Labels | "Small gang · 2–10", "Fleet · 11+", "Logistics" | "Small gangs", "Fleets", "Remote repair" | The words pilots use |
| Most-flown hulls | Rows with a small picture and a bar | Six picture cards with the name and the number of pilots | The ships are the best part of the page |
| Pilots in alliance tribes | A table of eight | Gone | Cut in review |
| Leadership | CEO and directors, and a tab | People: CEO, directors and recruiters, and a tab that adds structure managers | A visitor will talk to the recruiters |
| Hall of fame | On About | On the People tab, after the leadership | It is about people |
| Fly with us | Requirements, recruiters, button | Requirements and button | The recruiters are just above it |

**Applying**

| Part | Today | Approved | Why |
| --- | --- | --- | --- |
| Requirements | On the Apply tab | Step 1 of the application | The first thing to know is whether you can |
| The form | In a window over the page | Step 2, on the same page | It is long, and both steps now share one layout and one address |
| The end of the form | Apply and Close | One button after the last question, with nothing fixed to the bottom | Our first boards had a bar there that counted the answers left. The missed question says it better |
| A missed question | "Fill this in to apply." under the field | The question is outlined, with what to do under it | It shows from a distance |
| Links above the first question | Content, values, story | Only values, where the pilot agrees to them | Links lead away from a form |
| After applying | A grey button in the header, and steps on the Apply tab | A panel above the tabs, with one button | A waiting pilot looks at the page, not at Apply |

**How the typical month got its shape**

1. Three large numbers over 90 days, beside the two bar panels. It looked primitive, and nobody thinks in 90 days.
2. A figure for a month, with a small chart, in the same narrow panel. It was taller than its neighbours and left them half empty.
3. Approved: one panel the full width of the page, in three columns. Fight size and roles sit side by side under it.

## Structure

**Desktop.** One 1152 column.

- The number strip, the typical month, People and the hall of fame all use the same three columns, 14 apart. Their inner
  lines fall on the column edges.
- The six ship cards are two to a column. Fight size and roles are three cards wide each, so their edges meet too.
- Panels have 24 of padding. Large numbers are 48. Section headings are 40, with 64 above and 20 below.
- In the typical month, the figure is on the left of each column and its chart on the right (180 wide, bars up to 76). Every
  chart starts at zero and has its own scale, so compare months, not metrics.
- The application is one 800 column.
- The status panel sits between the name and the tabs, so it shows on every tab.

**Phone.**

- The three tabs share the width. While an application is open there are two, at the left.
- Ships slide sideways, and the last one is cut off to show there are more.
- The typical month keeps three columns, with each chart under its figure (bars up to 40).
- Fight size and roles become two tabs in one panel. So do the three hall of fame lists.
- The steps after applying run down, with the button last and full width.
- There is no bar fixed to the bottom of the window. Today's "Submit application" bar goes.

## Style

| Element | Look |
| --- | --- |
| Page | `#0d0d0d`, with panels `#191919` and a thin border |
| Figures, then their labels | Heading font in white, then `--fleet-yellow` in the text font |
| Charts and bars | `--fleet-yellow`, square corners, the month's figure on top |
| Ticks and finished steps | `--fleet-yellow`, never green |
| Timezones | Outlined labels: EUTZ, USTZ, AUTZ |
| A missed question | `#ff8070`: a 2px outline 14 outside the question (8 on a phone), and the same colour for the message |
| Red buttons | One on each screen. "Apply anyway" and "Move it here" are grey |

## Where the data comes from

- **Tabs:** `CorporationTabs`, with Apply as a real link after all the panels, so a screen reader isn't promised a panel.
  Old `#apply` addresses go to `/alliance/corporations/{slug}/apply/`.
- **Page facts:** `backend/eveonline/helpers/corporations/about.py`, computed and cached by the corporation refresh, never on
  a page view. Private fleets are left out, because the page is public.
- **Heat map:** kills by hour, from `EveCharacterKillmailAttacker`.
- **Typical month:** the median pilot of each of the last three full months, then the average of the three. A pilot counts from
  the month after they joined, and one who did nothing counts as zero.
- **Hours in voice:** left out. `DiscordChannelActivityRecord` has minutes in Discord, but Mumble only records when a pilot
  connects (`VoiceAuditEvent`), so the figure would drop for every corporation whose fleets use Mumble. It needs Mumble's
  minutes first.
- **Requirements:** `backend/applications/requirements/`, the same check that guards sending an application.
- **Reminders:** `backend/applications/nudges.py`. The panel shows the date of the last one; it doesn't send any.
- **Kept answers:** in this browser's local storage (`frontend/app/src/helpers/corporations/application_form.ts`).
- **After a no:** `rejection_reason` and `rejection_note` are for reviewers, and never reach the applicant.
