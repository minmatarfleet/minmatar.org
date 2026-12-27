# Mentors page: what changed, and how it is built up

Status: approved design, built ([#4002](https://github.com/minmatarfleet/minmatar.org/issues/4002), [how it works](../../learning/mentors.md)). The screens are
the images in this folder, with made-up pilots and numbers. They are captures of a prototype on the site's own code.

It was approved in the first round. The ask was "something better than these buttons": five buttons under the tabs, on three
rows on a phone.

## Where each button went

| Button today | Who needs it | New place |
| --- | --- | --- |
| Find a mentor | Every pilot | The Mentors tab itself |
| Class requests | Mentors | "Your classes" at the top of the same page, with a count on the tab |
| Mentor settings | Mentors, and pilots who asked to mentor | The gear at the end of the Learning Center tabs |
| Program | Learning managers | Admin, under Learning: People, Classes and Reports |
| Metrics | Learning managers | The fourth tab beside those |

Gone: the three number cards on Class requests (pilots mentored is still on the mentor's own card), the "classes done" line, and
the hint beside "Did these happen?".

## Structure

**Your classes.** One list for both sides: requests to a mentor, and classes a pilot booked. A row has the arrow, a portrait, a
name with a line under it, and its state on the right. The mentor's row leads with the pilot, and the pilot's row with the class.

**Order.** Requests, then classes that need a "How did it go?", then booked classes. The first row that needs an answer starts
open, and only one is open at a time. The buttons are inside the open row. With no classes the section isn't there.

**Below it** the list of mentors, unchanged.

| Desktop | Phone |
| --- | --- |
| Date and time on one line | Two lines |
| An open row lines up with the name | It uses the full width, with the buttons sharing a line |
| Metrics shows every column | Timezones and Answers in are left out of the mentors table |

## Style

| Element | Desktop | Phone |
| --- | --- | --- |
| Tabs to content | 24 | 24 |
| Between sections | 40 (32 in Admin) | 40 (32 in Admin) |
| Closed row | 64 high, portrait 40 | the same |
| Page edge | as today | 16, was 9 |
| Padding inside a tab | as today | 5, so four tabs, the count and the gear fit in 358 |

A state that needs an answer is `--fleet-yellow`. A date is `--highlight`.

## What the site has to build on, and what it lacks

- **Admin** already has Guides, Certificates, Onboarding and Skillsets under Learning (`frontend/app/src/json/manage_screens.json`,
  with a copy in `backend/manage_hub/screens.py`). The mentor program was missing from it.
- **The gear and the count** need `get_mentors_me` on every Learning Center tab, not only on Mentors.
- **Your classes** joins two calls: `get_mentors_home` and, for a mentor, `get_mentoring`.
- **Old addresses:** Discord messages link to `/learning/mentors/mentees/` (`backend/learning/mentors/discord.py`), so it has to
  lead to the Mentors tab.
- **`Flexblock gap="24px"` does nothing.** It wants a token such as `var(--space-s)`. The learning pages have no gap under their
  tabs because of it.
- **Not drawn:** an open booked row (Message on Discord, Add to calendar, Change time, Cancel) and a mentor with nothing waiting.

## Settled while building

- An open booked row has every action it had: Message on Discord, Add to calendar, Change time (mentors) and Cancel.
- A mentor with nothing waiting sees their booked rows, all closed. With no classes the section isn't there.
- A pilot's own request that waits for a mentor comes last.
- The page edge on phones stays 9 until the Learning Center moves to the shared page layout (#4007), which has 16.
