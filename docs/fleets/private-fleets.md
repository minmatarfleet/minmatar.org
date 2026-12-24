# Fleet invites and private fleets

Any fleet's FC can invite pilots over Discord DM from the fleet's Invites tab: new pilots who haven't flown with us yet, friends, a tribe group or a corporation. Each pilot answers with the characters and ships they're bringing, says I'm in with no ship yet, or says they're sitting out.

A private fleet is an alliance fleet that only the invited know about. It never goes on the schedule. Pilots who are in join a private coordination thread under the audience's channel (#pings for the alliance audience), where the start ping goes. Everything else about the fleet works as usual.

Wireframes: the "Private Fleets", "Standard Fleet Invites", "Weekly Fleet Invite Limit" and "Timezone-Aware Fleet Invites" design canvases (Oct 2026).

## Invites on a standard fleet

On a fleet that isn't invite only, an invite is a nudge, not access: the fleet stays on the schedule and gets its usual start ping.

| Rule | |
|---|---|
| Who invites | The fleet's FC (its creator) and superusers, while the fleet is upcoming. |
| New pilots | The Invite pilots dialog's New pilots tab invites the onboarding lists from the latest alliance health snapshot: First week (in the alliance 7 days or less, no fleets) and Under 3 fleets (past their first week, fewer than 3 fleets); `onboarding_rows` and `classify_onboarding_need` in `alliance/helpers/hygiene.py`. The Invites tab's empty state counts the first list. |
| Timezones | Groups, corporations and new pilot lists only reach pilots who play at the fleet time: the brackets whose window holds the start (`timezones.fleet_time.fleet_timezones`), or the nearest evening bracket when none does. The FC can untick one of several but can't untick the last or add others. Pilots picked by name or pasted, and pilots with no timezone yet, always go. A Strategic FC on a strategic or private fleet can pick any brackets or Any timezone (`can_choose_timezones`). See [Timezones](../timezones.md). |
| Weekly cap | A pilot gets one fleet invite in a rolling 7 days (`WEEKLY_INVITE_CAP`), whoever sends it and whatever the fleet type (Strategic, Non-Strategic or Training). An invite counts once it's made, unless its DM couldn't be delivered. Private fleet invites don't count and aren't capped. |
| Skipped picks | The FC can still pick a pilot who had their invite this week or turned invites off: the search row says "will be skipped", the chip is dashed with a Skipped tag, and hovering it names the fleet, when, and the day they can be invited again. Reach lists who the cap skips, soonest free first (`capped_pilots`). When every pick would be skipped, Send is off. Pilots already on this fleet can't be picked. |
| Send lock | A send locks the picked pilots' accounts (`select_for_update` on their `User` rows, in id order) and checks the cap again before it records invites, so two FCs sending at once can't both invite one pilot: the second send waits, then skips them (409 if nobody is left). The lock is per account, like the cap: a pilot's alts share one invite a week. Private fleet sends take no lock. |
| Stop fleet invites | A button on every standard fleet invite DM. It turns off the `fleets.invite` Discord notification preference, which Account › Notifications shows and can turn back on. Pilots who turned it off are skipped; private fleet invites still reach them. |
| The DM | "{FC} would like you on this fleet", the note, when, form-up and doctrine. Pilots invited from a new pilot list also get a link to the Your First Fleet guide. No opsec line. |
| I'm coming, no ship yet | From the fleet page's I'm coming button, while the fleet has no ships. The FC sees "No ship yet" in the Bringing column. Picking a ship later says I'm in too. |
| Invited as | Each invite keeps why the pilot was invited (`source_kind`: `first_week`, `more_fleets`, `pilot`, `tribe_group`, `corporation`, and the group or corp's name). A new pilot list wins, then by name, then a group, then a corporation. |

## Rules

| Rule | |
|---|---|
| Who can make one | Strategic FCs only (`fleets.manage_any`). It's an alliance fleet: never a tribe group fleet, never on a campaign. Set on create (`invite_only` on `POST /api/fleets`); copying a fleet keeps it. |
| Who can see it | Invited players (whatever they answered), its creator while they are in the community (`is_fleet_fc`), Strategic FCs and superusers. Everyone else gets a 404 from every `/api/fleets/{fleet_id}/…` route (`fleets/router.py` wraps them all), as if it didn't exist: a 403 would confirm it does. |
| Lists | Upcoming, History, Results and the desktop app show it only to its creator, Strategic FCs, and invitees who said I'm in. |
| Who invites | The creator and Strategic FCs. Invitees can't forward an invite; they can bring any of their own characters. |
| Answers | Picking a ship on the fleet page is I'm in. Sitting out clears the pilot's ships. A pilot can change their answer until the fleet starts. |
| Sending | On any fleet, Invite pilots picks tribe groups, corporations and pilots (search, or paste a list of primary character / Discord names), or invites one pilot from the tab's search; players already invited (and the creator) are left out. The FC never sees waves: each send is stored as one (`EveFleetInviteWave`) for its picks, note and pacing. One bulk send goes out at a time, at most 300 players; a single pilot can be invited alongside it. On a private fleet, a Strategic FC can Re-ping no answers: it DMs everyone who hasn't answered a short "Still coming?" nudge, as a reply to their invite DM (which has the details): hit Sitting out so the FC isn't waiting. At most once every 15 minutes. |
| Opsec line | Every DM, the thread summary and the top of the fleet page say: "Invite only. Don't mention this fleet in any channel, on comms or in chat." |
| Thread | A private, not invitable Discord thread named `Op <id>` (the name shows in the audit log). The bot adds the creator and every Strategic FC when the fleet is created, and each pilot who says I'm in; Sitting out removes them. A pinned summary shows the ship targets. The bot locks and archives it when the fleet ends or is cancelled. |
| Start ping | Posted once in the thread with `@everyone`, which in a thread reaches only its members. The sender checks the thread is a private thread (channel type 12) first and refuses otherwise. Never a pre-ping. |
| After the fleet | Hidden until its creator or a Strategic FC declassifies it (`POST /api/fleets/{id}/declassify`, once it's over). It then shows in History and Results and counts in every metric. Invites, answers, the leak trace and the thread stay private. |
| Leak trace | Each invite keeps its send, why the pilot was invited, when the DM went out, the answer and when the pilot first opened the fleet page (`first_viewed_at`). Only Strategic FCs see the last one, and only on a private fleet. |

## What leaves out an undeclassified private fleet

- `fleets.helpers.visibility.alliance_fleets_q` (fleet metrics, results, FC stats, surveys) and `visible_fleets_q` (v3 lists, the desktop app's Recent tab; for viewers limited to their own groups also metrics, the campaign Fleets tab and role guides, see `docs/tribes/tribe-publishing.md`).
- `groups.helpers.feature_access.fleet_hidden_from`, so every `can_use_feature(..., fleet=...)` check fails for people who can't see it.
- The #schedule message (`fleets.tasks.update_fleet_schedule`, even once declassified), the public feed (`feed.router.members_only_fleet_ids`) and the corp pages' attendance (`eveonline.helpers.corporations.about`).
- Pre-pings (`send_discord_pre_ping`) and the audience start ping (`EveFleet.notify_discord`).

## Ship targets

Any fleet can have ship target lines: a name, a count and the hulls (`ship_type_ids`) or EVE groups (`group_ids`) that count, e.g. 40 Dreads, 40 TFIs, 20 Logistics. A hull or group may sit on one line only; each signed-up character counts once per line. `GET`/`PUT /api/fleets/{id}/targets`.

Every surface shows a line the same way (`ShipTargetMeter`): the name, a bar and one number, how many more are needed (orange) or Met (green). Lines keep the FC's order.

- **Invites tab** (`partials/fleet_ship_targets_component`): managers edit one line at a time (name, how many, hulls or groups from a search; one already on another line says so, and picking it moves it). With no lines yet, they start from the fleet's doctrine, one line per EVE group with its hulls filled in (`GET …/targets/suggestions`), or copy a past fleet's lines (only fleets they created). Hulls signed up on no line are listed for managers (`GET …/targets/unmatched`).
- **Find pilots** (fleets that haven't ended, for whoever manages their invites): lists alliance players not yet invited who own a hull for a short line, from ESI assets, nearest the form-up first (`GET …/targets/{target_id}/owners`); Invite invites them.
- **Ship picker**: Still needed bars, each option says which line it fills and whether it's still needed, hulls a character owns come first, and a character not bringing anything is offered an owned hull for a short line (`GET …/targets/mine`).
- **Invites tab, Invite pilots reach panel and thread summary**: the same lines; the pinned summary says `14 / 40 · 26 needed` or `✓ Met`.

## Sending

DMs go out from `fleets.tasks.send_fleet_invite_wave` at about one a second, not one task per player: opening many new DM channels at once trips Discord's anti-spam (error 40003). Thread adds are paced the same way. The DM is sent by `fleets.helpers.private_fleet_discord.send_invite_dm` (not `notify_user`: an invite can't be muted, and must carry its own buttons); its message id is kept so the bot can edit it once the pilot answers, when the fleet starts, and if it's cancelled (on any fleet).

## Data and API

- `EveFleet.invite_only`, `declassified_at`, `discord_thread_id`, `discord_summary_message_id`.
- `EveFleetInviteWave` (fleet, number, sent_by, note, the picks including `onboarding` buckets, finished_at) and `EveFleetInvite` (fleet, wave, user, answer, answered_at, source_kind, source_name, first_viewed_at, sent_at, dm_delivered, the DM's ids, in_thread). One invite per fleet and user.
- `EveFleetShipTarget` (fleet, name, target, order, ship_type_ids, group_ids).
- FC (and Strategic FCs on a private fleet): `GET /api/fleets/{id}/invites`, `POST …/invites/preview`, `POST …/invites/waves` (`onboarding: ["first_week", "more_fleets"]` on a standard fleet; `timezones`: bracket codes or `["any"]`, null for the fleet's own; the preview reports `other_timezones`, `other_timezones_by_bracket`, per-pick `picks` counts and per-bucket `onboarding` counts), `POST …/invites/reping` (private fleets, Strategic FCs only: `can_reping`), `GET …/invites/candidates?q=&pilots_only=&timezones=` (pilots carry their `timezone` tag; groups and corporations their `members` and `in_timezone` counts) (each row says why it can't be invited: `invited`, `opted_out`, `capped`, and for `capped` the invite that counts; `opted_out` and `capped` rows can still be picked and are skipped), `POST …/invites/resolve` (paste of character / Discord names), `POST /api/fleets/{id}/declassify`.
- Pilots: `POST /api/fleets/{id}/invites/me/out`, `POST /api/fleets/{id}/invites/me/in` (in with no ship; the website's I'm coming button uses `POST /api/fleets/{id}/coming`, which says I'm in too). The bot's Sitting out button (`fleet_invite:out:<invite id>`, `bot/app/fleet_invites`) calls `POST /api/fleets/invites/{invite_id}/discord-out`; Stop fleet invites (`fleet_invite:stop:<invite id>`) calls `POST /api/fleets/invites/{invite_id}/discord-stop`.
- `DISCORD_PRIVATE_FLEET_CHANNEL_ID` overrides the thread's parent channel; unset, it's the audience's channel. The bot needs Create Private Threads, Manage Threads and Mention Everyone there.

## Website

- New fleet form: "Invite only" switch for Strategic FCs.
- Fleet page: on a private fleet the opsec banner (with Open coordination thread and I'm sitting this one out); on a standard fleet an invited pilot's banner (`FleetInviteBanner.astro`: Sitting out, and the first fleet guide for new pilots; I'm coming at the top of the page says they're in, and the banner goes). Invites tab for whoever manages invites, Ship targets on the Invites tab, Still needed in the ship picker, Declassify in the Privacy section of the Settings tab (the gear).
- Invites tab (`FleetInvites.astro`): one panel with the ship targets, then every invited pilot. The header invites one pilot from a search (`partials/fleet_invite_candidates_component?mode=single`; pilots who can't be invited say why) or opens Invite pilots. The status tiles split the pilots once (In, Sitting out, No answer, Not delivered = pending with a failed DM), filter the list, and carry the follow-ups: Re-ping under No answer (private fleets, Strategic FCs only), Copy fleet link under Not delivered. Columns: Pilot, Invited as, Status, Bringing ("No ship yet" for I'm in without ships), Answered, and Opened on a private fleet for Strategic FCs. The Bringing column names a character only when it's an alt.
- Invite pilots (`FleetInviteDialog.astro`): a Timezone row (the fleet's brackets; Change for a Strategic FC who can choose), New pilots (standard fleets), Select names (groups, corporations and pilots) or Paste names, a note, a preview of the DM (with the DM's own buttons: I'm available, I'm not available, and Stop fleet invites on a standard fleet), and the reach panel (`FleetWavePreview.astro`: who gets a DM, who is skipped and why, including Other timezones by bracket, who owns a hull for each short line).

## Fleet invite feedback

One round, sent by hand, only to pilots who were delivered an invite. It is not part of the quarterly community survey, and it does not run after every fleet.

A qualifying invite has `dm_delivered` true, a fleet `start_time` in the past, and a fleet status other than `cancelled`. The window is 28 days, using `sent_at` when set and `created_at` otherwise. Pilots who turned off `fleets.invite` are left out. The cohort is frozen at send: one row per pilot, every qualifying invite, newest fleet first. Later answers do not change it, and a second send does not add pilots. A closed round is not opened again.

A private fleet is stored and shown as "Private fleet" plus the time. Its objective is not stored on the row, not shown on the form, and not included in the results.

Strategic FCs (`fleets.manage_any`) run the Discord command `/fleet-invite-feedback` with `preview`, `remind`, or `close`. Remind and close do nothing unless `confirm` is set. The full send is only `python manage.py send_fleet_invite_feedback --send` on the production host. `--user <username>` DMs that one account and does not open the real round. `--dry-run`, `--remind`, and `--close` are the same helper as Discord. The DM is the notification `fleets.invite_feedback` (Discord on by default, so a pilot can turn this message off without turning fleet invites off). The message lists the pilot's own invites (up to 10, private fleets as "Private fleet") and has two buttons, Answer and Answer on the website, and no Mark as read button. Answer opens the form as a Discord pop-up: the bot loads it from `POST /api/fleets/invite-feedback/discord-form` and saves it to `discord-submit` (service token plus the pilot's Discord id). The pop-up has five fields at most, so Other's reason is the comment. The last question is a required Yes/No, "Should we keep direct fleet invitations?" (`keep`). Each saved answer records `source` (`web` or `discord`). The website form is `/fleets/invite-feedback/`. It is not in the nav. While a real round exists, upcoming fleets shows one "Invite feedback" link to the results, and only for Strategic FCs. A one-account DM does not show that link. Results hide any cut, other than All, with fewer than 5 submitted answers. Quotes have no name, fleet, or date.
