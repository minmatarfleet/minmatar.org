# Dual citizens: what changes, and what it builds on

Status: approved, not built ([#4232](https://github.com/minmatarfleet/minmatar.org/issues/4232)). The screens are the images in this folder.
The pilots, their faces, the other group and all figures are made up, so don't use them to check a build.

A dual citizen flies with us and in another group. Leaders want to know which character that is, and a flag on the account asks the pilot
to link it.

## What is wrong today

- The application asks, and keeps the answer only as text in the application. Nothing is stored on the account.
- Nobody asks again after the application, and leaders can't see who the other character is.

## Who can flag, and what happens

| Who | How | When it counts |
| --- | --- | --- |
| The pilot | Says yes on the application | When the application is sent |
| A leader, or a recruiter for an applicant | "Flag as dual citizen", with a reason | Right away |
| An assistant, for a signed-in leader | Shows who and why, for pilots that leader can flag | After the leader's yes |

- The flag only asks. No page locks, and an application can be sent and accepted before the character is linked.
- The pilot gets one Discord DM that opens their account page.
- The box stays until the character is linked, or a leader removes the flag. "I'm not a dual citizen" sends a reason to their CEO.
- The flag ends when a leader removes it, or when the linked character joins one of our corporations.

## Where everything went

| Today | New place |
| --- | --- |
| Two boxes on the application, "existing player's alt" and "in another alliance" | One question: No, or "Yes, I also fly in another group" |
| Text fields for the main's name and the other alliance | Gone: the linked character says both |
| The answer in the application's text | "Dual citizen character" above the applicant's characters |
| Nothing on the account page | A box at the top of Characters, above the ones for characters to log in again |
| Nothing for leaders | "Dual citizen, not linked" in the list, "Dual citizens not linked" in Needs attention, and who and why in History |

## Words

- **Dual citizen character**, never "main": the site already uses "main" for the character that stands for the account, and linking never
  changes it. The box says so: "Member Pilot stays your main."
- **Public scopes only**, beside the button.

## Look

- The box is a `ComponentBlock` with the yellow border of `EsiReaddBlock`: a dashed empty portrait of 72px, the heading, one line, and one
  red button at the right edge. "I'm not a dual citizen" is an underlined link below. On phones the button is full width and the links are
  centred.
- The tab's "1 to fix" and the menu's count are the live ones. The flag adds one.
- Flagging and removing are secondary buttons at the foot of an opened member. Both open a small dialog, a bottom drawer on phones.

## What it builds on, and what it lacks

- `frontend/app/src/pages/account.astro` and `EsiReaddBlock.astro` for the box. `init_character_error_count_component.astro` for the count.
- `CorporationApplicationForm.astro`, `application_form.ts` and `l3arn_application.ts` for the question.
- `corporation_members/MemberDetail.astro` and `MemberRow.astro`, and `MEMBER_ATTENTION_GROUPS` in `helpers/corporations/detail.ts`.
- `add_character` in `backend/eveonline/endpoints/characters/` turns a Public login for a known character into Basic. This link has to
  stay Public.
- A character with no roles gets `NO_TAGS`. The dual citizen character shouldn't.
- If the linked character changes owner, the pilot links one again.
- The assistant tool needs the `/mcp/` page updated.

## To settle

- Whether to flag pilots already accepted who said yes and have no character in another group on their account. Recommended: yes.
- Reminders after the first DM. None is drawn.
