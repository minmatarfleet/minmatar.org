# Interim chiefs and chief volunteers

A tribe or group with no chief still shows a chief: whoever stands in. A
tribe page then says **Help wanted**; a group shows its chiefs and open seats
on its Members tab, where members of 30 days or more volunteer. The alliance
executor gets a Discord DM and appoints someone, or says not now. The tribe
chief can also seat any member of a group in their tribe directly.
Wireframes: https://claude.ai/artifact/4KNNTmH9Q8LS3hMWwxKF7z; the group
seat flows: https://claude.ai/artifact/7UgQVr8dBXR2PPAHkzKtuH

## Any number of chiefs

A tribe has one chief. A **tribe group** has any number
(`tribes.TribeGroupChief`; one row per pilot, in the order they were seated),
and every one of them leads the group. Nobody fills a timezone: each chief is
shown with their own timezones, home first, from their `PilotTimezone`.

`TribeGroup.chief_target` is how many chiefs the group wants (0 to 20,
default 2). While it has fewer, the missing ones show as **open seats**: they
are what members volunteer for and what the "Looking for" notice counts. At
or above the target no seat is open and nobody is asked for help, but the
tribe chief can still add more. The group's tribe chief and structure managers
set it in the Settings tab, Chiefs section.

- Every seated chief manages the group (`user_can_manage_group`) and uses the
  tribe-chief features wired to it, such as `freight.manage` for the
  Freighters group.
- Every seated chief is pinged: new applications, the pending-application
  reminder, help tickets, and external-guild alerts.
- Every seated chief is in the `Tribe - Chief` auth group.
- `chief` on the API is the first seated chief; `chiefs` lists every chief,
  then the open seats.
- Until migration `0066` a group had one chief per timezone. The unused
  `region` columns stay on `TribeGroupChief` and `TribeChiefVolunteer` so the
  previous release keeps working during a deploy; a later release drops them.

## Who shows as chief

1. **Group:** its seated chiefs. With no seat filled, the tribe chief, as
   **Interim chief**. Else the alliance executor, as **Interim chief**.
2. **Tribe:** the tribe chief. Else the alliance executor, as
   **Interim chief**.

The executor is the owner of the character in
`settings.ALLIANCE_EXECUTOR_CHARACTER_ID` (env
`ALLIANCE_EXECUTOR_CHARACTER_ID`, default 634915984, BearThatCares); `0`
turns the fallback off. `tribes.helpers.chiefs.ChiefResolver` resolves all of
it and looks the executor up once per request.

**An interim chief acts as chief.** A chiefless group's tribe chief already
managed it; the executor now also leads a chiefless tribe and every group in
it:

- **Manages membership:** `user_can_manage_group` and `user_is_tribe_chief`
  (`tribes.helpers.permissions`) and the tribe-chief feature gates
  (`groups.helpers.feature_access._evaluate_tribe_chief`) count the
  executor for tribes without a chief (`tribes.helpers.executor`).
- **Gets the pings:** new applications (`tribes.membership_requested`), the
  pending-application reminder mention, help-ticket mentions for the group's
  category and external-guild alerts go to the acting chief.
- **Tribe - Chief auth group:** the executor is in it while any active tribe
  has no chief.
- The website treats the acting chief as the group's leader
  (`tribe_group_is_leader`).

The executor is not added as a member of the tribe's groups (tribe chiefs
are, by `ensure_tribe_chiefs_have_group_memberships`, in each group they can
join themselves).

## When a seat ends by itself

A chief must be able to join what they lead (`tribes.apply`), like a member.
When a pilot's affiliation changes, `offboard_from_tribes`
(`tribes.helpers.offboarding`) empties their seat in each group they can no
longer join, and their tribe seat when none of the tribe's active groups is
open to them (a tribe without active groups keeps its chief). The task
`remove_tribe_members_without_permission` checks every chief again every two
hours, so a seat also ends when the pilot becomes alumni, their account is
deactivated, or the group's allowed affiliations change. A chief On Leave
keeps their seats while their affiliation may join; superusers always do.
Switching `tribes.apply` off pauses applications and ends no seat. A
structure manager can seat someone who can't join, but that seat ends at the
next check. Each emptied seat is in the tribe's configuration log as
`chief_left`, by "Automatic", with who held it; seating them again is by
hand.

## Volunteering

- A **tribe** seat takes offers from pilots who may join the tribe (the
  `tribes.apply` feature, same as applying).
- A **group** seat takes offers only from its active members of
  `CHIEF_MIN_MEMBER_DAYS` (30) days or more, counted from when their
  membership became active (`approved_at`, else `created_at`): leaving and
  rejoining starts the count again. They also need `tribes.apply`. A newer
  member gets a 403 that says the date they can volunteer from; anyone else
  gets a 403 too, and no DM goes out.
- One waiting offer per pilot and group, with an optional note (500
  characters). A group with no open seat refuses offers.
- **Withdraw:** the volunteer can take back a waiting offer
  (`POST /chief-volunteers/{id}/withdraw`). It becomes `closed` with
  `decided_by` the volunteer, and the executor's DM changes to say so.
- The offer DMs the executor (`tribes.chief_volunteered`), with **Appoint as
  chief** and **Not now** bot buttons (`tribe_chief:appoint:<id>`,
  `tribe_chief:decline:<id>`) and an **All volunteers** link to the seat's
  page.
- **Appoint** makes the pilot chief. For a group it also makes them an active
  member; for a tribe, `ensure_tribe_chiefs_have_group_memberships` adds them
  to every group. Once no seat is open, the
  other waiting offers become `closed`; until then they stay open.
- **Not now** leaves the seat open.
- **The tribe chief seats a member directly**, skipping the 30-day rule:
  `PUT /{tribe_id}/groups/{group_id}/chief` is open to the group's tribe
  chief as well as structure managers, for one of the group's active
  members (`set_chief`). `replaces_user_id` swaps or removes one chief; without it
  the pilot is added. Waiting offers close once no seat is open, also when the
  target is lowered. They search
  members with `GET /chief-candidates?q=&tribe_group_id=`.
- The DM is edited once answered (`update_chief_volunteer_dm`): what happened,
  no buttons.

## Data model

`tribes.TribeGroup.chief_target`: how many chiefs the group wants.

`tribes.TribeGroupChief`: `tribe_group`, `user` (`region` is unused).

`tribes.TribeChiefVolunteer`: `tribe`, `tribe_group` (empty for the tribe
seat), `user`, `note`, `status` (`pending`, `appointed`, `declined`,
`closed`), `decided_by`, `decided_at`.

## API

Additive fields on `TribeSchema` and `TribeGroupSchema`. `chief` keeps its
meaning: the real chief, or null.

| Field | Meaning |
|---|---|
| `chiefs` (groups) | Every chief, then an entry per open seat: `label` (home timezone, or empty), `timezones` (home first), `user_id`, `chief` (null if open, or on a hidden roster the viewer can't see), `is_open`, `has_volunteered`, `offer_count` (waiting offers, on the first open seat, only for viewers who seat chiefs) |
| `chief_target` (groups) | How many chiefs the group wants |
| `acting_chief` | Who the page shows as chief. Null if nobody. A hidden roster names its chief only to signed-in members who can see alliance rosters or that group's roster; logged-out visitors get null. An interim stand-in stays public |
| `chief_is_interim` | The seat is open: show Help wanted |
| `can_appoint_chief` | The viewer is the executor |
| `has_volunteered` | The viewer has a pending offer for this seat |
| `can_volunteer_chief` (groups) | The viewer may volunteer now: a member of 30 days or more |
| `chief_volunteer_from` (groups) | For a member short of 30 days: when they may volunteer |
| `chief_offer_id` (groups) | The viewer's waiting offer, to withdraw |
| `can_seat_chief` (groups) | The viewer is the tribe chief or a structure manager |

| Route | Who |
|---|---|
| `POST /api/tribes/{tribe_id}/chief-volunteers` `{tribe_group_id?, note}` | Pilots with `tribes.apply` for the seat; a group's members of 30 days or more |
| `GET /api/tribes/{tribe_id}/chief-volunteers?tribe_group_id=` | Executor |
| `PUT /api/tribes/{tribe_id}/groups/{group_id}/chief` `{user_id, replaces_user_id?}` | Structure managers, and the tribe chief with a group member: add, swap or remove one chief |
| `PUT /api/tribes/{tribe_id}/groups/{group_id}/chief-target` `{chief_target}` | Structure managers and the tribe chief |
| `GET /api/tribes/chief-candidates?q=&tribe_group_id=` | Structure managers; with `tribe_group_id`, the group's tribe chief, searching its members |
| `POST /api/tribes/chief-volunteers/{id}/withdraw` | The volunteer |
| `POST /api/tribes/chief-volunteers/{id}/appoint` and `/decline` | Executor |
| `POST /api/tribes/chief-volunteers/{id}/discord-appoint` and `/discord-decline` `{discord_user_id}` | The bot, for the executor's click |

## Website

- Group and tribe headers show the acting chief's portrait; an interim one
  has an orange frame and an **Interim chief** label.
- A tribe page's Help wanted banner sits under the tribe header: who stands
  in, and **Volunteer** (a dialog with the note).
- A group's **Members tab** opens with **Chiefs** (`TribeGroupChiefSeats`,
  partial `tribe_group_chief_seats_component`): a card per chief with
  their timezones, then the open seats. Open seats show only to the group's members
  and to whoever seats chiefs, with a + when the viewer can act: members of
  30 days or more **Volunteer**, the tribe chief and structure
  managers **Appoint** (a member search), a newer member sees the date they
  can volunteer from, and a volunteer sees their offer waiting and
  **Withdraw**. Non-members and signed-out visitors see only the chiefs.
  The Fleet Commanders group (`pulse.fleet-commanders`) shows the seats only
  while one is open to the viewer: its Members tab is the commanders in rank
  tiers instead (see [group-settings.md](group-settings.md)).
- Members also see a one-line notice above the group tabs ("Looking for
  2 chiefs", linking to the Members tab) and the open-seat
  count on the Members tab. Nobody else does, and the group page has no
  Help wanted banner.
- The executor reviews offers on the group's Settings tab, Chiefs section
  (`#chief-volunteers`), with Appoint (confirm) and Not now.
- Group catalog tiles show the interim chief, with no Help wanted tag.
- The Manage membership Leadership block shows the interim chief and the tag.
- Orange (`--attention`) means only this: the seat is open.
