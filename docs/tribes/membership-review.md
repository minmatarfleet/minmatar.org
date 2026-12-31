# Membership review for tribe chiefs

A group's chiefs (anyone `user_can_manage_group` allows) decide who joins on `/alliance/tribes/{tribe}/{group}/members/`. The page replaced a single long list of requests with Approve and Deny buttons. It shows one pilot at a time, explains why they qualify, and tells the pilot the decision on Discord.

## The page

Three tabs: **Requests**, **Members** and **Audit log**. **Invite members** is beside Group settings ([tribe-invitations.md](tribe-invitations.md)).

Requests and Members are a queue on the left and a review pane on the right (`MembershipQueue`, `MembershipReview`).

- **Requests** lists pending applications, oldest first. The filter chips are All / Qualified / Unqualified.
- **Members** lists the group's members, longest-serving first. The filter chips are Active / Invited / Inactive / Unqualified; one with nobody in it is hidden. Invited lists the group's invites. Former members (inactive) stay listed so a chief can see who left and why.
- Clicking a row loads that pilot's review into the pane (htmx, `tribe_group_membership_review_component`). `J` and `K` move through the visible rows.
- Qualified means a committed character of the pilot meets a requirement right now, at the requirement's staging locations. The chip uses `characters_meeting_requirements_batch(..., respect_locations=True)`; the review pane decides met the same way (one character holding both the hulls and the skills), so the two always agree.

The review pane has three tabs for a request:

| Tab | Shows |
| --- | --- |
| Qualifications | Each requirement, met or not. Ships: every hull of the listed types on the characters the pilot applied with, which character owns it, where it is, and whether that location counts. Skills: each required skill with each applied character's level. |
| Background | Every character on the pilot's account (applied or not, with corporation and skill points: chiefs see alts the pilot didn't apply with, as the design asked), an activity summary (fleets, kills, voice over the last 90 days against full members of the same corporation, as tiers from well below to well above), and the trial summary (fleets per week from start to promotion, who promoted them, and the corporation's average trial length). |
| History | This group's earlier decisions about the pilot: applications, approvals, declines with their reason and message, removals. Hidden when there is none. |

For a member the tabs are **Capabilities** (the same requirement check, so a chief sees a member who no longer qualifies), **Activity** (group fleets and kills in the group's hulls over 90 days, against the group's other members, and alliance activity against their corp) and **History**.

The **Audit log** tab lists every membership change in the group, newest first: who decided, what, the reason and the message.

## Decisions

**Approve** opens a dialog with the group's default note to new members, which the chief can edit for this pilot. The note goes in the Discord DM. The group default is set in the group's Settings tab, under New members (`TribeGroup.welcome_note`, `TribeGroupMembershipSettings`). Without an edited note the default goes.

**Deny** opens a dialog with:

- a reason: Missing a required ship or asset, Missing required skills, Needs more alliance activity, Still on trial, Other (`DECISION_REASONS`, `tribes/helpers/membership_decisions.py`). Picking one fills the message with a suggested text the chief can change;
- a message to the pilot (up to 1000 characters);
- a wait before the pilot can apply again: right away, 7, 14, 30 or 90 days (`COOLDOWN_DAYS`). The dialog shows the date.

The decline is stored on the membership (`reapply_after`) and on its history row (`decision_reason`, `message`; `changed_by` is the chief). Until the date passes, `POST .../memberships` refuses a new application with "A chief declined your last application. You can apply again from 19 Jan 2027." Applying again after the wait clears the old decline from the pilot's view. A chief can still invite the pilot during the wait; accepting the invite clears it.

For members, **Mark inactive** ends the membership without calling it a removal (`DELETE .../memberships/{id}?inactive=true`, history reason `inactive`); **Remove** is the existing removal. Both ask first with a red button (`destructive_confirm_attributes`).

After any decision the membership area re-renders in place, without reloading the page (`MembershipWorkspace`, swapped by `tribe_group_membership_review_component`). It stays on the same tab, filter chip and section, opens the next pilot the filter shows (below the decided one, else above), and shows a one-line status ("Declined. Your reason goes to them on Discord."). Approving from the invite pop-up (`from=invite`) shows a toast and searches again, with the pop-up open.

## The URL

The page keeps what is open in its query string, so a reload or a link shared with another chief opens the same view, and the server renders it without first showing another tab (`src/helpers/membership_page.ts`):

| Parameter | Values | Default |
| --- | --- | --- |
| `tab` | `requests`, `members`, `audit` (an old `invitations` opens Members on the Invited filter) | the pilot's tab when `m` is set, else Requests when there are requests, else Members |
| `m` | a membership id, or an invite's id with a minus sign | the first pilot the filter shows |
| `filter` | Requests: `all`, `qualified`, `unqualified`. Members: `active`, `invited`, `inactive`, `unqualified` | the first chip |
| `section` | `qual`, `back`, `hist` | `qual` (Qualifications / Capabilities) |

Clicking a tab, a row, a chip or a section replaces the URL in place (no new history entry each time). Older links that named the tab in the hash (`#members`) still open that tab.

## What the pilot sees

- **Discord DM** on approve (with the note) and on decline (with the reason, the message and the date they can apply again), with a link button to the group. Both are on by default, unlike other new DMs, because they answer something the pilot asked for. Pilots turn them off in their notification settings ("My tribe applications approved" / "declined", `notifications/types/tribes.py`).
- **The group page** shows a Declined panel above the tabs while the latest decision is a decline: who declined, when, the reason and the message (`TribeGroupDeclined`). The Apply button is disabled and reads "Apply from {date}" until the wait ends.

## API

Chiefs only (403 otherwise). Paths are under `/api/tribes/{tribe_id}/groups/{group_id}`.

| Method | Path | Does |
| --- | --- | --- |
| GET | `/membership-queue?view=requests\|members\|inactive` | the queue rows of one view |
| GET | `/memberships/{id}/review` | everything in the review pane |
| GET | `/membership-audit` | the audit log |
| POST | `/memberships/{id}/approve` | approve; optional body `{note}` (the group default when left out) |
| POST | `/memberships/{id}/deny` | decline; optional body `{reason, message, cooldown_days}` |
| DELETE | `/memberships/{id}?inactive=true` | mark a member inactive (without `inactive`: remove) |

Approve, deny, leave or remove, and accepting an invite lock the membership row (`locked_membership` in `tribes/helpers/membership_decisions.py`) and read it again, so when two people decide at once the second sees what the first did: approve and deny answer 400 once it is no longer pending.

The approve and deny bodies are optional so older callers keep working. `TribeGroupMembership` responses carry `decision_reason`, `decision_reason_label`, `decision_message`, `reapply_after`, `decided_at` and `decided_by_name` when the latest decision is a decline.

## Data and code

- Models: `TribeGroup.welcome_note`, `TribeGroupMembership.reapply_after`, and the decision fields on `TribeGroupMembershipHistory` (migration `tribes/0065_membership_decisions`).
- Review data: `tribes/helpers/membership_review.py`. Activity and trial comparisons reuse the alliance health snapshot (`alliance/helpers/trial_peers.py`, the `corp_90d` peers and `trial_lengths`), so the page builds no rollup per request. The trial section's fleet and kill queries are bounded to the trial window.
- Decisions and DMs: `tribes/helpers/membership_decisions.py`.
- Website: `pages/alliance/tribes/[tribe_id]/[group_id]/members.astro`, `pages/partials/tribe_group_membership_review_component.astro`, `components/blocks/Membership*.astro`, `TribeGroupDeclined.astro`. Stories: `Features/Corporations and tribes/Membership review`, `Membership queue`, `Tribe group declined`.
- Tests: `tribes/tests/test_membership_review.py`, and the e2e spec `testing/e2e/specs/tribe_group_membership_review.e2e.mjs` on the seeded Capitals / Dreads group (`app/management/commands/_membership_review.py`, invented pilots only).
