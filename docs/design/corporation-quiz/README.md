# Corporation quiz: what changed, and what it builds on

Status: approved design, built in [#3838](https://github.com/minmatarfleet/minmatar.org/issues/3838). How it works now is in
[corporation-quiz.md](../../applications/corporation-quiz.md). The screens are
the images in this folder. Sizes are measured on the boards, in pixels: use the nearest token, not the number.

The pilots in the Discord screens are made up. The corporation names and numbers are on the public corporation pages, as they
were on Dec 23, 2026.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| "What size of corporation?" pictures | Portraits scaled by picture height, seven in one line | Portraits lined up by head, cropped to the shoulders, three for small and two rows of seven for big | Heads came out in different sizes, neighbours covered faces, and the ends were cut off |
| Foot of those pictures | A hard edge above the label | A fade into the card's fill | The bodies looked cut in half |
| Where the flow starts | The Our corporations page | That page, and the reply to "apply" in Discord | Newcomers ask in Discord first |
| "apply" before the quiz is live | A version with only "See all corporations" | Gone | Both ship together |

## Structure

**The questions**

- Four, in this order: what, when, experience, size. A tap answers and moves on, so there is no Next button. Back keeps the
  answers.
- Four bars show the progress. The question is the page's heading, with no text under it.
- "When do you play?" is in the pilot's own time. The browser's timezone turns the answer into EU, US or AU. Changed in #4010:
  pilots tick every time that fits, then press Next, and it is matched on kills. See
  [quiz-when-you-play](../quiz-when-you-play/README.md).

**The result**

- One corporation, with the slide's own art. Then a line for each answer: a tick and the corporation's own number, or a dash
  and what they have instead. A miss is shown, never hidden.
- One red button, Apply. It opens the application from [the corporation page design](../corporation-page/README.md) (#3815). Learn more is grey.
- Up to two other corporations, each with the reason in one line ("Once you have some kills"). Never one that doesn't fly
  when the pilot plays.
- "Your closest match" replaces "Your best match" when what they want to do or when they play is a miss.

**Phone**

- The first question is two columns of pictures. The others are one column. Every question fits on one 844 high screen.
- The two buttons share one row, with the red one on the right.

**Discord**

- The bot answers with one card: a title, two sentences, one picture and two link buttons.
- When "apply" was itself a reply to someone, the bot replies to that person.

## The matching rule on the boards

Points for each answer that fits: experience 5, activity 4, timezone 3, size 1. The most points come first.

| Answer | Fits when | Where the site has it |
| --- | --- | --- |
| New to EVE | It is the Academy | A setting to add |
| New to PvP | It asks for no kills, skill points or ships, and isn't the Academy | `applications/requirements/` |
| Small gangs, big fleets | 45% of kills in small gangs, 50% in fleets | Fight size, `eveonline/helpers/corporations/summary.py` |
| Mining, black ops, capitals | Its pilots do it | `activity_pilots` in `backend/eveonline/helpers/corporations/about.py` |
| When | The region is in its timezones | `prime_timezones` |
| Small, big | Under 40 pilots, or 40 and more | Pilot count |

Run over all 162 sets of answers, nine corporations come first at least once: the Academy 54 times (every "New to EVE"),
Minmatar Extraction Company 34, Rattini Tribe 28, and six others 6 to 9 times each. Wizards And Warlocks, Adeptus pinguinus and
Belt to Asteroid never do, because their timezones or profile are empty.

## Style

| Element | Look |
| --- | --- |
| Page | The slides' own background, with no cover |
| Answer cards | `#191919` with a dark red glow behind the picture. No border until picked, then 2px `--fleet-yellow` and a yellow label |
| Hours | 24 blocks, `--fleet-yellow` for the hours meant. Weekends has seven |
| Group portraits | Heads one height in each row: 27% of the picture for the back row, 34 to 36% for the front, 36 to 40% for three people. Back row at 80 to 90% brightness |
| Ticks | `--fleet-yellow`, never green. A miss is a dash in grey |

## What it builds on, and what is missing

- **The slides:** `CorporationsSlider`, `CorporationSlideLayout` and the CEO and ship art they already load. "Take the quiz" goes
  beside `link_label`.
- **Portraits:** each one needs its head's top, chin and middle stored, since the pictures are cropped differently.
- **Tracked links:** `/go/<code>/<target>` (`backend/recruitment/scout_links.py`, `frontend/app/src/json/scout-links.json`)
  makes codes and counts visits without bots. It knows only scout replies, and nothing carries the code on to the application.
- **The bot:** `bot/app/client.py` doesn't listen to messages. Link buttons are in `bot/app/npsi/views.py`.
