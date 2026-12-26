# "When do you play?": what changed, and what it builds on

Status: approved design, to build in [#4010](https://github.com/minmatarfleet/minmatar.org/issues/4010). It changes one step of [the corporation quiz](../corporation-quiz/README.md) and one
line of its result. The screens are the images in this folder. The percentages on the result are made up. Sizes are measured on
the boards, in pixels: use the nearest token, not the number.

## What changed between the first boards and the approved ones

| Part | First | Approved | Why |
| --- | --- | --- | --- |
| Whose time it is | "09:00 to 17:00" with no label | "Your time" and "EVE time" side by side, each with the time now | Nobody could tell if it was local time or EVE time |
| How many answers | One tap, then the next question | Tick every time that fits, then Next | Few pilots play at one time only |
| Weekends | A fourth choice beside the times of day | A column of its own beside Weekdays | People play at different times on weekends |
| Bars of 24 hours | On every card | Gone | The two times in words say it |
| EVE time | Yellow | Grey | Yellow looked like a picked answer |
| Rows | Daytime, Evenings, Late nights | Mornings, Afternoons, Evenings, Late nights | Mornings and afternoons are different players |

## Structure

- Four rows and two columns of tick boxes. The rows cover the whole day with no gaps: 6 to 12, 12 to 18, 18 to 23 and 23 to 6,
  on the pilot's own clock.
- The pilot's time is white and in their own style, 12 or 24 hours. "12 PM" is written "noon". EVE time is always 24 hours.
- Next is off until something is picked. It is the only red button.
- The result has one line for all the picks: "When you play", with the share of the corporation's kills in those hours.

**Phone** (under 1150px wide the rows already use this layout)

- The two times go under the row's name, and the EVE one ends in "EVE". The two tick boxes stay beside them.
- The clocks and the column names are drawn once, above the rows.
- Everything fits on one 390 by 844 screen. At 360 by 740, Next is cut off at the bottom edge and needs a short scroll.

## Sizes and style

| Element | Look |
| --- | --- |
| Row | 98px high on desktop and phone, 10px apart, `--component-background` |
| Tick box | 28px, in a cell at least 68px high on desktop and 80px on phones. The whole cell is the target |
| Picked | Cell with a 2px `--fleet-yellow` outline, box filled `--fleet-yellow` with a black tick |
| Row name | Norwester, white, `--step-2` on desktop and `--step-1` on phones |
| Times | Montserrat 600 with even-width digits. EVE time is the same text, greyer |

## The matching rule

Today one answer becomes a region (EU, US or AU) and is compared with the corporation's listed timezones. Several picks don't fit
in one region, so the approved rule uses the corporation's kills instead:

1. Turn the picked hours into EVE weekdays and hours.
2. Take the share of the corporation's kills in those hours.
3. It fits when that share is at least the median corporation's share for the same hours.

Tried on the 255 sets of picks from three timezones (765 in all), with the eight corporations that had more than 100 kills in 30 days:

| Rule | Sets where every corporation fits | Sets where half of them fit |
| --- | --- | --- |
| A fixed share, 30% of kills | 474 | 20 |
| At least the median share | 3 | 762 |

With the median, each corporation fits in 384 of the 765.

## What it builds on, and what is missing

- **Kills by EVE weekday and hour:** `_heatmap` in `backend/eveonline/helpers/corporations/about.py` already counts them for the
  corporation page. The quiz doesn't read it yet (`backend/recruitment/quiz_corporations.py`).
- **The rule:** `fits_region` and `region_pilots` in `backend/recruitment/quiz.py`. Both decide the points, the tie and which
  other corporations are shown.
- **The saved answer:** `QuizResult.when` holds one choice. It has to hold several, and keep the old ones readable.
- **The page:** `CorporationQuiz.astro` and `frontend/app/src/helpers/corporations/quiz.ts`. The page has no question with several
  answers today, and `Next` is new.
