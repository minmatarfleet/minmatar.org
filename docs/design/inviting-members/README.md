# Inviting members: what changes, and what it builds on

Status: approved, not built ([#4198](https://github.com/minmatarfleet/minmatar.org/issues/4198)). The screens are the images in this folder.
The pilots, their faces and all figures are made up, so don't use them to check a build.

A chief opens this to ask pilots into their tribe group, and then needs to know that the invites went out and who hasn't answered.
How invites work today is in [tribe-invitations.md](../../tribes/tribe-invitations.md).

## What is wrong today

- The picks live in the form's Alpine state, which nothing resets on close.
- After a send, the search text and results stay. A failed send clears the picks too, after the pop-up has closed.
- One pilot who can't be invited rejects the whole send. The 11th pick does nothing and says nothing.
- "Invites sent" is one small line above the tabs, and the Members tab doesn't show invites.
- The hint says any character matches. The search only finds main characters, on purpose, so that it never reveals alts.

## Where everything went

| Today | New place |
| --- | --- |
| Picked chips, search, results with checkboxes | One list: results while typing, picks when the search is empty |
| Note, always open | Behind "Add a note" |
| "Can be invited" under each name | Gone. Only pilots who can't be invited have a reason |
| Approve for someone who applied | Kept, on their row |
| "Invites sent" line | The toast, with a View link |
| Invitations tab | Invited, a filter in the Members list |
| Invite members inside that tab | The red button beside the title |
| Withdraw, Copy invite link, the note, who invited | The opened invite |
| Joined invites | Active members |

## The pop-up

- It always opens empty. It keeps the picks only when a send fails.
- Picking adds a row and clears the search. The button counts: "Invite 3 members".
- Results: pilots who can be invited, then who applied, then the rest, dimmed, with the reason.
- At ten picks, "You can invite 10 at a time." replaces the search.
- When a pilot can't be invited after all, the row dims with the reason, and the button invites the others.
- The lists scroll inside, so the button is in view at 1280 by 700.

## The toast

| Rule | Value |
| --- | --- |
| Place | Bottom centre, 24px above the bottom bar. On phones 16px from both edges and from the bar |
| Size | 64px high, at most 560px wide, 16px text, 44px close button |
| Content | A few words, one link at most, up to three portraits |
| Leaves | After about five seconds. A failed one is red and stays until closed |
| More than one | Two at most, the newest at the bottom |

Something is done: use a toast. Something failed in a form: say so in the form. Something needs a decision: use a dialog. No Undo when the
action can't be undone, such as a Discord DM that has gone out.

## Invited pilots

- **Group page, Members tab:** Invited sits above Group members, only for people who manage the group. Undelivered first, then the one that
  expires soonest.
- **Membership page:** Invited is a filter beside Active. Declined, expired and withdrawn invites are under "No longer waiting". An empty
  filter is hidden.
- **Opened invite:** beside the list on desktop, under its row on phones.

## What it builds on, and what it lacks

- `ButtonInvitePilots.astro` and `tribe_invitation_candidates_component.astro` hold the pop-up, `MembershipQueue.astro` and
  `MembershipWorkspace.astro` the membership page. Phone pop-ups follow [phone-drawers](../phone-drawers/README.md).
- **No shared toast exists.** A `.toast` class is used in four places, and about 125 files write their own status line. A new shared
  component needs a person's justification.
- **The pilot search has no corporation**, which the logo needs.
- **A send answers for the whole batch.** It has to name the pilots who couldn't be invited.
- **Not drawn:** a toast together with the [Deployment Update](../deployment-update/README.md) card. The card should wait.
- The New menu in the screens was removed after they were taken (#4193).
