# Standard toasts: what changes, and what it builds on

Status: approved ([#4243](https://github.com/minmatarfleet/minmatar.org/issues/4243)). The shared toast, the copy buttons and the Fleets, Account, Tribes, Corporations, SRP, Market, Industry, Loyalty Points, Ships and doctrines, Campaigns, Structures, and Learning, mentors and posts areas are built (reporting a structure or moon follows with Universe); the other areas follow in the order of the audit.
How to use it is in `docs/frontend-design.md`, "Toasts". The screens are the images in this folder: the site's own code with test data, so don't use their figures to
check a build. [audit.md](audit.md) lists all 261 messages by area, with today's words and the new ones.

A pilot who finishes something sees it confirmed in the same place, in the same way, on every page.

## What is wrong today

- The shared toast (#4204) is used by three partials. Everything else says it in its own way: a green line, two kinds of green box, a pop-up
  to close, a button that changes its words, a bubble, an old red box, a last screen with Done.
- 82 of the 261 actions say nothing at all.
- A common pair is a pop-up when it fails and nothing when it works.

## The rules

| Message | How it shows |
| --- | --- |
| It worked | Toast with a tick. Leaves after 5 seconds, and waits while it is pointed at or has the focus |
| It worked, with one next step | The same, with one link or Undo, never both |
| Copied | Toast that names what was copied. A new copy replaces the last one. The button's words don't change |
| It failed, with no form open | Red toast with "!", stays until closed, "Try again" when that can work |
| It failed in an open form | Stays in the form, at the field |

- **Words:** a few, in the past tense, naming the thing ("Pricing saved", "AC Wolf copied"). No full stop, and no "successfully".
- **Undo** only where the site can already reverse the action. Retiring a fit or doctrine gets it, in place of the confirm before it, and
  the pilot lands on the list they came from.
- **Changing page:** when the action opens another page, the toast shows there.
- **Two at most,** the newest at the bottom, as today. Deployment Update waits for them, as today.

## What stays in the page

- What is wrong in a form, beside the field.
- A control that shows its own new state: a switch, a tick, a new order.
- Something the pilot asked for: a price, search results, a report being made.
- How the page is right now: orders paused, voice down, a part that didn't load.
- News and invites: Deployment Update, a notice from coordinators, an invite to answer.
- **"Your tokens need updating" stays a pop-up,** with its 2FA steps, and so does the main character's banner that goes with it.
- "Application not sent" on a corporation's page (its button is that page's main one) and the color blind prompt (it shows the two colors).

## Sizes

| Rule | Value |
| --- | --- |
| Place | Bottom centre of the content, so past the sidebar on desktop, 24px above the bottom bar. On phones 16px from both edges |
| Over a phone drawer | Above the drawer's buttons |
| Size | At least 64px high, at most 560px wide, 16px text on phones, 44px close button |
| Mark | 24px: a gold tick, or "!" in a ring when it failed. Portraits take its place |

## What the build needs

Done in the first part: everything about the toast itself, and the copy buttons outside SRP and the account, application and Members pages.

- `Toast.astro` and `helpers/toast.ts`: an action button (Undo, Try again), a key so that a copy replaces the last one, the mark, and a way to
  carry a toast to the next page.
- **Toasts couldn't be seen over native dialogs.** `FittingView`, `ContentViewer`, `FittingRing` and `PhoneMenu` open with `showModal()`,
  which puts them above everything and makes the rest of the page inert. The toast has to sit inside the open dialog.
- `ClipboardButton` sends the toast itself. That covers most copy buttons, and about 16 files write their own.
- Once nothing uses them, remove `manage-saved`, the old `.toast` in `_global.scss` and the copies of the green box.
- Go area by area, in the order of the audit. Update "Toasts" in `docs/frontend-design.md` with the first part.
