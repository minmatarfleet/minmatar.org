# Quiz links: making and reading them

Status: approved design (2026-12-24), built in [#3838](https://github.com/minmatarfleet/minmatar.org/issues/3838). How links
work is in [corporation-quiz.md](../../applications/corporation-quiz.md). Pilots, names and counts on the screens are made up.

![The list, a link opened, and a new link](list.webp)
![Making a link, for a place and for one pilot](make.webp)
![Phones](phones.webp)

## What it is for

A recruiter picks where to post next. So the list sorts on accepted pilots, then applied, then opened, and accepted is the
one bold number. Zeros are grey.

## Structure

- **Where:** the third tab of Corporation applications, after Active and Records.
- **A line:** the place's icon, the name, and three counts. On a phone, opened and applied go under the name.
- **A line opened:** the address with Copy, who made it, Rename, and the corporations the quiz matched people with.
- **Make a link:** six places, then a name filled in from the place and today. The same dialog then shows the address to copy.
- **One pilot:** asks for the pilot's name, and gives a message that says the link shows us what they did with it.

## Decided

| Question | Answer |
| --- | --- |
| Who may use it | The whole alliance, links named after one pilot included (BearThatCares, 2026-12-24) |
| Scout replies | Left out: they are answers to one thread, not links to use again |

## What differs from the boards

- The address is shown without `https://`, but copied with it, and the message to a pilot shows it whole: Discord only makes
  it a link that way.
- "Other" has no name filled in: "Other, Dec 24" would say nothing later.
- In the list, a pilot's link has "Copy message" too, so the bare address isn't sent without saying that we see it.
- Renaming happens in the opened line, with Save and Cancel. The boards show only the link that starts it.
