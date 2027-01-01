# Campaigns

Live campaigns over a set of theaters: Faction Warfare systems, structure
recon, or both. A campaign is a named operation that runs for a month or two;
everything an Alliance pilot does inside those theaters is counted, on all of
their characters. Nobody enlists.

This file records what the code does today and is the reference for it.
`docs/campaigns/fw-campaigns-plan.md` is the original plan, kept for its
reasoning; its header lists where the build went a different way.

## Campaign kinds

| Kind | Page reads as | Typical theaters |
| --- | --- | --- |
| `faction_warfare` | Contest, plexes, advantage, system cards | Listed FW systems; optional structures (e.g. Dal) |
| `strategic` | Opponent header, structure recon + timers, capital/ship boards | Structures and the systems they pull in |

Kinds are display presets. Matching is the same: an Alliance pilot's character
on a mail in a listed system, or on a mail that destroys a campaign structure.

## Admin

Operators configure campaigns in Django admin (`/admin/campaigns/campaign/`).
The campaign list and detail pages show a cog for staff (or anyone with
`campaigns.change_campaign`) that opens the change form. From one campaign
change page you can edit identity (name, tagline, description), lifecycle,
commander's order, Discord, scoring JSON, systems (including `is_fw_objective`),
areas, parties (enemy/ally characters, corps, alliances, factions), structures,
and fittings. Saving an FW objective system with a goal auto-creates a default
arc when none exists. Structure affiliation (hostile / friendly / neutral) is
derived from matching owner or affiliated alliance against campaign parties.

List actions on the campaign changelist:

- **Propose week targets from arcs** — runs `propose_week` for the selection
- **Draft commander's order from week plan** — fills the order text as draft
- **Publish commander's order** — clears the draft flag so members see it live

Week targets, arcs and activity rows also have their own
changelists for deeper tweaks. Tagline, parties, commander's order and
campaign fittings appear on the member-facing campaign pages; leave the
order as draft until you publish it. Linking a structure timer to a campaign
in admin (or via the timer API) creates the recon row and grows the theater.

## Undisclosed campaigns and coordinators

`Campaign.undisclosed` keeps a campaign to its managers and the coordinators
they invite (`campaigns/services/disclosure.py`). Everyone else gets an
Upcoming Campaign: the start time, nothing more, reached by
`public_key` because the slug spells the name. The API does the redaction:
the list, the detail, every sub-resource (404), the desktop overlay, fleet
detail and the timers board. The migration that added
it marked every strategic campaign that had not started.

Coordinators (`CampaignCoordinator`) are EVE characters invited by name, in
the alliance or not; whoever owns the character on the site gets the
coordinator view. Like everyone, they read the Overview and Battles
(`GET /{slug}/war` and `/battles`, on an undisclosed campaign too); beyond
that, only the parts in `coordinator_scopes` (sides, structures, timers,
fleets, fittings), and they can link their own Discord server
(`CampaignDiscordLink`). A role or an invite only adds: an alliance member
who holds a role keeps every member tab on a disclosed campaign
(`campaign_tabs` in `frontend/app/src/helpers/campaign_features.ts`). Adding the bot goes through Discord's OAuth2 code
grant (`DISCORD_CAMPAIGN_BOT_REDIRECT_URL`), for our server and theirs, and
asks only for what was picked first
([discord-bot-permissions.md](../../docs/auth/discord-bot-permissions.md)).
Inviting a coordinator DMs the character's owner (notification type
`campaigns.coordinator_invited`, on Discord and web push) with a
link to the campaign page; a character nobody owns yet gets it when someone
signs in with it (`CampaignCoordinator.invite_notified_at`).

### EVE mail to people not on the site

Only people who haven't signed in to the site are mailed. An invite to a
character nobody on the site owns, by role or as a coordinator, is mailed to that character at once
(`services/invite_mail.py`, through
[EVE mail](../../docs/notifications/eve-mail.md)): who added them, to which
campaign, what it lets them do, a link that signs them in (Discord, then
EVE's login for that character, then the campaign) and, for a role holder
not on it, a link to the coordination Discord. Settings → Coordinators shows
when they were mailed, "Sending mail" while it is on its way, or why EVE
refused it, with "Send EVE mail" or "Mail again" (at most once an hour):
`POST /{slug}/coordinators/{id}/invite`, or the role's own
`POST /{slug}/roles/{kind}/members/{id}/invite`. Once they sign in, a
pending invite gives them the notification, without a mail. Each invite form
has a switch for the mail, on by default (`send_mail` on both endpoints); with
it off, "Send EVE mail" on their row still works.

## Deployment

A deployment location (`EveLocation.deployment_active`) can serve a campaign
(`EveLocation.deployment_campaign`, set on the structure's Settings tab or in
the location admin). While the campaign is scheduled, active or paused, the
deployment bar floating at the foot of every page names it with View campaign
(`/api/structures/locations/stagings`, `campaigns`). The station itself goes
only to alliance members and the campaign's members (managers,
coordinators); everyone else gets the campaign without it. An undisclosed
campaign is left off for anyone it is undisclosed to.

## Campaign roles

Five roles, Coordinator, FC, Diplomat, Recon and IT (`CampaignRole`), mirror
roles on the campaign's coordination Discord server
(`services/roles.py`). **Discord decides who holds them**: the 15-minute
`sync_all_campaign_roles` beat (and Sync now on the Roles tab) reads the
server's members and rewrites `CampaignRoleMember` rows to match. Role
names are matched on the first sync, only on a coordination server of the
campaign's own (on ours, "FC" is every alliance FC); managers can point a
role at any Discord role.

A role holder sees an undisclosed campaign (viewer role `coordinator`) and:

| Role | Reads | Changes |
| --- | --- | --- |
| Coordinator | sides, structures, timers, fleets, fittings | sides, structures, timers, battle reports, who holds roles, their own Discord server |
| FC | structures, timers, fleets, fittings | campaign fleets, private ones included; battle reports; without `fleets.create`, schedules allied fleets ([docs/campaigns/ally-fleets.md](../../docs/campaigns/ally-fleets.md)) |
| Diplomat | sides | sides |
| Recon | structures, timers | structures, timers |
| IT | nothing | their own Discord server |

IT is an allied alliance's tech person: they add our bot to their
alliance's Discord server and pick its channels (`CampaignDiscordLink`),
without reading the plan. Linking a server is the `discord` area: managers,
Coordinator and IT role holders, and coordinators invited before roles
(`discord_link_helpers.links_own_server`). FC, Diplomat and Recon do not
link servers, and the Discord tab shows only for those who may.

Settings, disclosure, the order, the theater and the Discord role mapping
stay with managers. Adding someone by character makes a pending `site` row
that already counts on the site; once its owner links Discord and is on the
server, the sync gives them the Discord role. Linking Discord (a new
`DiscordUser`, the `campaigns_role_link_sync` signal) queues
`sync_campaign_roles` on commit for every unfinished campaign holding a
`site` row of theirs (by user, or by a character they own) whose role has a
Discord role, so they don't wait for the 15-minute beat; a queue failure
never breaks the link. When Discord refuses the role (often 403 / 50013:
the bot's role sits below the campaign role, or it lacks Manage Roles), the
row keeps the reason in `grant_error` and the time in `grant_failed_at`,
and the roster shows "Couldn't give role" with that reason instead of
"Waiting for Discord"; the next grant that goes through clears both.
Removing someone takes the Discord role away too. The owner of an added character gets a DM naming
the role; when they aren't on the coordination server it carries a link to
join it (`services/role_invites.py`: one week-long invite per server, made
by the bot in the system channel or the first channel @everyone sees, and
shared for six days). A character nobody owns yet gets an Eve mail at once
(above), and the DM when its owner signs in (the `EveCharacter` signal, rows with no `invited_at`). Each holder
row has an "Invite to Discord" button when they aren't on the server and
"Re-invite" when they are (`POST /{slug}/roles/{kind}/members/{id}/invite`):
both send the DM again, the first with a fresh join link. "Re-invite" on a
pending `site` row whose holder is on the server, has linked Discord and
whose role has a Discord role first tries to give them the role there (the
same grant the sync makes, recording or clearing `grant_error`); on success
the row becomes a `discord` one, and the response's `granted` says whether
it happened. `discord`-source rows still sync only from the server. The roster's
`on_server` reads the role sync's cached member list, never Discord.
Invited coordinators (`CampaignCoordinator`) keep working
unchanged, with `coordinator_scopes`; new invites always carry a role.

### Inviting from the coordination Discord

Settings → Coordinators invites by character with a role picker, and lists
everyone on the campaign's own coordination server
(`GET /{slug}/roles/suggestions`, `services/role_suggestions.py`, cached
and rebuilt by every role sync, so the page never waits on Discord and ESI) with the character each one most likely
flies: `linked` (their Discord is linked on the site, so their main),
`site` (a cleaned nickname, display name or username is a character here)
or `esi` (the same names, by ESI's exact-name lookup). Tickers in brackets
and `| suffixes` are dropped first, and the account username counts only
when the member set no server nickname or display name. The ticker they
wear (`[FRONT] Aiel` → `FRONT`) groups the list and checks the guess: when
the character's corporation and alliance tickers don't include it, the row
is a `mismatch` (most likely a name twin) and inviting it needs the
character named. Tickers are looked up only as needed: the alliance's
first, the corporation's only when that is no match. The guess is stored only when someone
invites that member (`POST /{slug}/roles/{kind}/members` with
`discord_user_id`, optionally overriding `character_name`): with the role
mapped to a Discord role they get it there at once and the row is a
`discord` one; otherwise it is a `site` row tied to their Discord id. A
sync keeps the invited character on a `discord` row until its holder links
Discord. A holder with no linked account and no invited character gets the
same guess the invite list makes from their nickname (`[FRONT] Aiel
Bladesire` is Aiel Bladesire), with portrait and alliance on the People tab;
a guess whose character wears another ticker than the nickname is left out.
Our alliance server is never listed.

A private fleet can count towards an undisclosed campaign only, and only
someone who may see the campaign can attach a fleet to it. The fleet list's
`campaign_id` filter returns nothing for an undisclosed campaign the caller
cannot see.

## Campaign Discord

The bot posts to four channels, picked on the coordination server
and on every coordinator's linked server (`CampaignDiscordLink`). Each pick is
a forwarding rule (`services/forwarding_rules.py`). The code is
`services/discord_posts.py`.

| Slot | What | Ping | When |
| --- | --- | --- | --- |
| `intel` | One embed per new structure and per new timer: type render, owner logo, side colour, corp/alliance, status, reinforce hour, fitting, recorded by | none | `attach_structure` creates a row; `attach_timer` links a timer for the first time (one timer line, no structure line) |
| `timers` | One timerboard message: upcoming timers by Enemy / Friendly / Other | none | Edited in place on timer changes and every 15 minutes |
| `schedule` | One fleet schedule message in the alliance #schedule format (by formup, emoji, EVE + local time, FC), with forming-now fleets marked | none | Edited in place on fleet changes and every 15 minutes |
| `fleets` | The alliance start ping (`fleets.notifications`) with the campaign as audience and the fleet's voice (a link on a linked server) | `@everyone` | A campaign fleet's status turns `active` (it started) |

- A linked server gets only what coordinators may see
  (`coordinator_scopes`): `structures` for structure intel, `timers` for
  timer intel and the timerboard, `fleets` for the schedule and pings. Its
  ping links to the campaign page, ours to the fleet page.
- Private fleets never show or ping. Standing fleets and gangs ping when
  they start, but are never on a schedule.
- Completed and archived campaigns post nothing and keep their last boards.
- See
  [docs/notifications/channel-forwarding.md](../../docs/notifications/channel-forwarding.md).
  `timers` and `schedule` are channel boards: one message per channel, also
  when several campaigns or the alliance use it. A draft campaign posts to its
  coordination server only.
- Intel goes through `discord.outbox` after commit; pings are routed by
  `fleets/helpers/start_ping_router.py`.
- Dev seed commands attach structures with `announce=False`.

### Reporting from Discord

`/campaign-timer` and `/campaign-structure` (bot `app/campaign_reports`)
open a pop-up form with the website's fields and post it to
`POST /api/campaigns/discord/report` (`services/discord_reports.py`):

- `/campaign-timer` is the website's Add a timer: type and state
  dropdowns, the Selected Item paste and the owning corporation; the
  timer's alliance is looked up from the corporation (`owner_alliance_name`).
- `/campaign-structure` is the website's Report a structure: type
  dropdown, the Selected Item paste, owning corporation, the fitting
  (ship scan) and a reinforcement hour dropdown. It lands on the campaign
  only; the website's form also reports to Structures, which needs its
  pick-a-match step.

They are global commands, so they work on the coordination server and every
linked server; elsewhere the API answers that the server runs no campaign.

- The server picks the campaign: scheduled, active and paused campaigns
  whose coordination server or a linked server it is (ours stands in for
  a campaign that names none). With more than one, the reporter picks it
  in the command's `campaign` option (autocomplete from
  `GET /api/campaigns/discord/report-campaigns`).
- Who may report: a Recon, FC or Coordinator role holder, matched on the
  Discord id (allies without a site account can report; their rows have
  no `created_by`) or through a linked site account, or the campaign's
  manager. The Alliance timers feature alone does not let a pilot report
  with a command.
- A timer becomes an `EveStructureTimer` linked through `attach_timer`, a
  structure goes through `attach_structure`, so both post to the intel
  channels and refresh the timerboard like a report from the website.
- On the website every participant adds a timer, no role needed:
  `disclosure.may_add_timer` (managers, coordinators and role holders, plus
  for a disclosed campaign the `campaigns.view` feature and its allies)
  gates `POST /api/structures/timers` with a `campaign_id`. The campaign
  detail's `can_add_timer` shows them the Add timer button.
- A timer already on the board (same structure name and system, coming out
  within 15 minutes of one that hasn't passed) is not added again: the API
  answers 409 "Already reported", with that timer when the pilot may see
  it, and the Add timer dialog and the bot's `/timer` say so.
- A party outside the alliance sends timers with a campaign timer token
  (`CampaignTimerToken`, minted in Settings → Timer API):
  `POST /api/campaigns/{slug}/timers`. The timer keeps the token
  (`EveStructureTimer.submitted_via`), so the board and the intel post name
  the party. The same token reads the whole board with
  `GET /api/campaigns/{slug}/timers` (its own, larger rate limit; on an undisclosed campaign only while timers are shared with coordinators). See [docs/campaigns/timer-api.md](../../docs/campaigns/timer-api.md).

Doctrines attach with `CampaignDoctrine` and bring their fittings in as
`CampaignFitting` rows; `CampaignFitting.enabled` hides one from the page.

## How a fact gets in

| Fact | Path | Notes |
| --- | --- | --- |
| Kills and losses | zKill stream → `feed.helpers.ingest` → `services.attribution` | The hook runs on every ingest path. `sweep_campaign_killmails` re-attributes the last 48 hours every 10 minutes. Systems added via structure attach get `FeedMonitoredSystem` with `source=campaign`. |
| Deployment theater | `services.deployments` → `feed.FeedDeploymentSystem` | Every system in a live campaign's theater (systems, structures, areas) is ingested by the feed. Amarr fleet pings there, and capital kills within `capital_watch_light_years` of `staging_system_id` (set in admin under "Discord and fleets"), go to the coordination intel channel only. See `docs/architecture/feed-and-rollups.md`. |
| Structure recon / timers | `services.structures.attach_*` · `EveStructureTimer.campaign` | Attaching a structure adds its system to the theater. Timer create (API) and saving a timer with a campaign in Django admin both call `attach_timer`. |
| Structure find-and-report week target | `plan.propose_week` · metric `structures_reported` | Strategic campaigns on ops systems (`is_fw_objective=False`) only; progress = structures created in that system this campaign week. |
| Ops areas (constellation / region) | `CampaignArea` | Guidance only; never FW objectives; never pull kill attribution. |
| Structure / capital flags | `services.attribution` + `STRUCTURE_TYPE_IDS` / `is_capital_ship_type` | Structure mails often have no victim character; our attackers still count. |
| Complexes, advantage sites, supply caches | `EveCharacterNotification` (stored by `eveonline.tasks.notifications`) → `services.sites` | FW only. Every character with the notifications scope is fetched every 10 minutes; `process_campaign_payouts` parses new payouts every 10 minutes, for every pilot, and attribution keeps the Alliance's. |
| Contested percent, victory points | public ESI FW systems feed → `services.snapshots` | FW systems; strategic campaigns skip when they have no systems. |
| Advantage | `services.advantage` | Exact from payouts; crowd-read absolute value. |
| Fleets | `services.fleets` | A fleet counts once someone sets `campaign` on it. |
| Points | `services.scoring` + `services.stats` | Recomputed into `CampaignParticipantDay`. Boards include `structure_kills` / `capital_kills`. |
| Awards | `services.awards` | Three awards when a campaign ends: Top Scorer (points), Plexer (complexes) and Ever Present (days fought, as on the pilots' stamps, not `active_days`). The weekly ones are now alliance-wide, outside campaigns: [docs/achievements.md](../../docs/achievements.md). |

| War by side and battles | zKill stream → `feed.helpers.ingest` → `services.attribution` → `services.battles` | Every killmail in the campaign's kill scope, one of our pilots on it or not, is copied to `CampaignSideKillmail` and scored by the side of its parties (`CampaignParty`): `destroyed` when an ally-side pilot killed something not ours, `lost` when an ally-side ship died to anyone else, `other` otherwise (third parties, friendly fire). After each sweep, `rebuild_feed_battles` groups the last 48 hours into `CampaignBattle` rows: kills in one constellation with no gap over 30 minutes. A mail stays in our battle only when an ally's mail in the same system is within 30 minutes of it; the rest of that constellation's kills are cut into their own runs, so a brawl hours later, or a third party fighting next door, is its own battle (`third_party` when it passes the 5v5 rule, `near_battle` pointing at our battle it overlapped). Each mail keeps who stood where (`victim_character_id`, `attacker_character_ids`, `ally_character_ids`), and `split_sides` finds the two sides from them: co-attackers fly together, allies fly together, a victim is on the other side from its attackers. A row is `kind=battle` with 5 or more pilots on each side (`BATTLE_MIN_SIDE`), else `kind=kills`; `our_pilot_count`/`their_pilot_count` say how many. `npsi` marks a battle whose side was mostly pilots outside the ally parties (an NPSI fleet with a few of ours in it). A third party's 5v5 or bigger in the kill scope, in systems no ally fought in, is kept too, marked `third_party`; its smaller fights are dropped. Report battles are always `battle` and never `third_party`. Mails recorded before participants were kept fall back to the old rule (3 kills) until backfilled. `GET /{slug}/war` counts only `battle` rows that are not third party; `GET /{slug}/battles` lists them (`services.battle_views.BattleFilters`): `kind=kills` for the smaller fights, `show=ours|third_party|all` (`third_party=true` still means `all`), `size` (by ISK we destroyed: 1B+, 10B+, 50B+, `BATTLE_SIZE_TIERS`), `with_alliance` (repeatable), `system`, `day` (EVE day), `npsi`, `report`, `multi_system`, `sort=newest|isk|pilots`, and `limit`/`offset` paging (a full page means there may be more). Each row has `battle_report_slug`, its /brs report once someone has opened it (`POST /{slug}/battles/{id}/report` makes it: [docs/fleets/battle-reports.md](../../docs/fleets/battle-reports.md)); the website's "View ›" links there, and the tab no longer links br.evetools or shows Mixed sides and Sides unknown, which the report's named sides replace. `GET /{slug}/battles/stats` takes the same filters and returns the totals, the four largest battles, ISK per EVE day (ours and third parties') and each filter option's count with the other filters applied. Each battle carries `isk_ours` (what our side destroyed), `size`, `mixed_sides` (a third party's pilot or an enemy on our side, or allies killing each other), `allied_count`, `undisclosed_phase` (before `start_at`), `sides_known` (every mail has its pilots) and `near_battle`. br.evetools' related page covers one system around one hour, so each battle lists its `systems` (when the fighting started and ended there, ISK destroyed and ISK we destroyed there, our alliances on those mails, and `links`, one per hour it reached); `brtools_url` is the hour it started. Systems without names are loaded from ESI (`tasks.load_battle_systems`, behind `esi_budget`). `seed_campaign_battles` adds a battle for each case the tab draws differently to a local campaign. `rebuild_campaign_battles <slug>` covers a longer window (the feed keeps 30 days), backfills the participants of older mails (`battles.backfill_participants`: the feed while it still has the raw mail, else ESI by hash, paced at 80 reads a minute and stopped when `esi_budget` has no room (`docs/architecture/external-limits.md`); `--no-esi` skips ESI) and regroups all of the campaign's battles; `rebuild_campaign_battles --all` does that for every counting campaign and every campaign with side killmails, to reclassify history. |
| Battle reports | `POST /{slug}/battles/reports` → `tasks.import_campaign_battle_report` → `services.battle_reports` | Managers, Coordinators and FCs (the `battles` area) add a br.evetools or zKillboard related link. The task reads the systems and time (from a related link's URL, or the br.evetools page preview), pulls those systems' kills in that window from zKillboard into the feed (`feed.helpers.zkill_backfill.backfill_system_window`) and records them for the report's battle, so they count even outside the campaign's systems or dates. It then backfills those mails' participants and recounts the battle's sides (a report whose mails have no pilots says Sides unknown); `rebuild_campaign_battles` recounts every report battle the same way. Kills in the report's systems that no ally fought in leave the battle (those only the report brought in are deleted). A battle within zKill's 7-day `pastSeconds` reach is read from that list; an older one from zKill's monthly listing for the month(s) it falls in. A br.evetools page that can't be read leaves the report `needs_link`; zKillboard not answering, a month too long to page, or an import that raises leaves it `unavailable` (adding the link again retries); no kills in the window leaves it `failed`. The Battles row says which. Removing a report (Remove on its Battles row, `DELETE /{slug}/battles/{id}`) takes back the kills only it brought in. |

How the feed records killmails and hands them to campaigns: [docs/architecture/feed-and-rollups.md](../../docs/architecture/feed-and-rollups.md).

## Counting rules

- **Every Alliance pilot counts, on every character.** `helpers.CampaignPilots`
  resolves the characters of everyone given the `campaigns.enlist` feature
  (people on leave and alumni are not). Someone who leaves later keeps what was
  already counted. Pilots used to enlist and pick characters; the three
  `CampaignEnlistment*` tables are no longer read or written and are dropped in
  a later release ([deploys](../../docs/architecture/deploys.md)). The roster
  and the Pilots totals list only pilots who did something in the campaign.
- **A kill counts once per pilot.** `services.stats._add_killmails` folds a
  pilot's characters on one mail into one kill and scores it with the number
  of distinct pilots on the mail, so a multiboxer's alts don't multiply a
  kill.
  Migration `0028_recount_multibox_kills` rebuilt the older days.
- **Corporation boards count each mail once.** `corporation_leaderboard`
  rolls pilots up by their main's corporation; its kill, ISK, structure and
  capital boards count distinct mails, so thirty members on one kill is one
  kill. `week_kills` counts distinct mails too. Summing day-row kills across
  pilots overcounts; don't do it for a corporation or campaign total.
- **Objective rows show the move since the week opened.** The weekly targets
  are judged against the week, so `GET /api/campaigns/overlay` returns
  `change_week` (from the last snapshot before the week opened, or the
  target's baseline for advantage rows) and `flipped`, next to the older
  `change_24h` that installed desktop apps still read. A system that changed
  hands this week shows Captured / Lost instead of a move.
- **Reading a system at a moment never scans its history.** Snapshots (every
  30 minutes) and advantage readings (every 10) are kept all season.
  `services.marks` finds each system's row at a moment (now, 24 hours ago,
  the week's open) in a two-hour window before it, with an indexed lookup
  for a system that has nothing there. The objective rows and the week's
  system progress use it (#3348).
- **A finished campaign reads as it ended.** "This week" is
  `helpers.campaign_week`: the calendar week while the campaign runs, its
  last week once it is over (completed, archived, or past `end_at`), and
  numbers are read at `helpers.campaign_clock` (now, or the end). So
  `GET /api/campaigns/{slug}/week`, the objective rows and the week boards
  show the final week, not an empty current one, and the week plan carries
  `ended`. The website then shows the final result (dates, week count,
  destruction) instead of the weekly panel, and the campaigns list gives it
  the past-campaign card. An end exactly on the Thursday 11:00 rollover
  closes the week before rather than opening an empty one.
- **Boards.** The site's leaderboard tabs are Kills, Complexes, Advantage
  and FCs (FCs ranks fleets led); the API also takes `isk`, `fleets`,
  `structures` and `capitals` (`BOARD_METRICS` in `services/stats.py`). The roster endpoint returns the pilots plus their
  roll-up by corporation (`serializers.roster_corporations`); the page shows
  the corporation table, the coverage chart and pilots by timezone bracket
  (`by_timezone`, from the `timezones` app; see `docs/timezones.md`).
- **No streaks.** Day streaks, their bonus and their notification were
  removed in migration `0026_remove_streaks`.

## Deliberate limits

- **No automatic backfill.** A campaign is created before it starts, and the
  sweeps look back 48 hours. `recount_campaign <slug>` counts a running
  campaign again from its first day, from the killmails and payouts already
  stored; it changes past weekly boards, so run it on purpose.
- **Unconfirmed event codes never score.** The calibration table
  (`EVENT_CODE_SEED` in `constants.py`, confirmed by migration
  `0025_confirm_complex_and_advantage_codes`) has 371, 516, 359, 373 and 367
  confirmed: 359 and 373 are complex captures (each payout carries an
  itemRefID), 371 the older complex capture, 516 the advantage-site family
  (10,000 LP flat, 15,000 for a supply cache; other amounts are shown but not
  scored) and 367 the kill payout. Any other code is stored and displayed but
  left unscored until somebody confirms it.
- **Ambiguous complexes are not named.** Several base LP tiers are exact
  multiples of each other, so a solo 15,000 plex and a 30,000 plex shared
  with one untracked pilot pay the same. Those rows keep their candidate list
  and stay unnamed; only an unambiguous tier gets a class.
- **Estimated advantage never scores.** A reading older than three hours is
  shown as an estimate and is excluded from objectives. Re-reporting the same
  system only scores once every two hours.
- **Pods never score**, on either side. The ship loss already cost the pilot.
- **Every read is gated on the campaign's visibility.** The roster endpoint
  names pilots and the coverage chart shows when the alliance is *not* online, so
  only a campaign explicitly marked `public` is readable without the
  `campaigns.view` feature, except by its allies (below). Anyone else may
  still open a disclosed campaign's page, signed out included, and read its
  Overview and Battles tabs: the detail answers with the briefing, dates,
  timeline and notice (`docs/campaigns/timeline.md`), sides, pinned post and feature switches (`serializers.public_detail`,
  `redacted` but not `undisclosed`), and `GET /{slug}/war` and
  `GET /{slug}/battles` answer anyone (`public._may_read_public`). Every other
  sub-resource stays behind the feature. An undisclosed campaign shows none of
  this, except to its managers, coordinators and role holders.
- **Allies read the campaign as members do.** A pilot whose character,
  corporation or alliance is on the campaign's Ally side (`CampaignParty`,
  side `ally`; faction parties do not count) passes the `campaigns.view`
  check for that campaign only (`disclosure.is_ally`). The detail says so
  with `viewer_ally`, and the website's campaign pages and partials let them
  in through `can_view_campaign` (`frontend/app/src/helpers/campaign_access.ts`).
  While the campaign is undisclosed they get nothing: only managers and
  coordinators see it.
- **Being in the alliance is being in the campaign.** Reporting advantage,
  taking the standing fleet and forming a gang need the `campaigns.enlist`
  feature ("Take part in campaigns") and nothing else, and are refused once
  the campaign has ended. On an undisclosed campaign they answer 404.
- **Entity matching is theater-scoped.** Opponents label boards; they do not
  alone pull every CVA mail in New Eden into the campaign.

## Known limits

- ESI reports when a pilot **joined** a fleet but never when they left, so
  standing-fleet minutes are bounded by the last time the poller confirmed
  the fleet existed rather than measured exactly.
- Complex class can only be called certain for base tiers that are not a
  multiple of another tier, because a solo capture and a shared larger one
  pay identically. Everything else keeps its candidate list and stays
  unnamed.
- Operational state needs the SDE jump-graph fixture. Without it, or for a
  system the fixture predates, the state is `unknown` and inference drops to
  low confidence rather than guessing.
- Timer `alliance_name` / `system_name` are strings; attach resolves system
  id from the SDE / monitored list and alliance id from `EveAlliance` when
  known. With no alliance given, it comes from the owning corporation: our
  `EveCorporation` row, else ESI (`structures.reported.owner_alliance_name`).
  Enemy citadels usually have no `EveStructure` FK.

## Not implemented yet

An FC attributes a fleet to a campaign from the fleet form, and everything
downstream of that works: attendance, fleet-linked kills, the fleet bonus and
the softer loss penalty. What is still only a contract is the campaign
creating a fleet *for* you: the ESI invite behind `standing-fleet/join`
(ticket 10) and gang fleets through the quick-start path (ticket 11). Until
then `form_gang` announces a gang on the timeline rather than creating a
tracked fleet, and the standing fleet records who holds it rather than
opening one in game.

Also outstanding: notifications (ticket 14) and the whole Phase 1b community
layer, whose columns (`supply_isk_delivered`, `project_isk_earned`) exist but
are written by nothing yet. `services.esi_gate` keeps one ledger, shared
by the campaign polls, the character notification poller
(`eveonline/tasks/notifications.py`) and intel's Local lookups (`intel/services/local.py`),
and reads ESI's headers where it can see them. A platform-wide limiter for
the rest of the backend is still a separate job.

## Calibration

A new event code is stored unconfirmed, and unconfirmed codes never score.
The five codes above are already confirmed; don't re-run the command for
them. When somebody establishes what a new code actually is:

```bash
pipenv run python manage.py confirm_fw_event_code <code> \
    --site-kind rendezvous_point --by "who confirmed it, and how"
```

That confirms the code and rescores the completions already recorded with it.
The table is also in the Django admin, but prefer the command: editing
`confirmed` by hand leaves the existing sites unscored.

## Running it locally

```bash
pipenv run python manage.py migrate
pipenv run python manage.py recount_campaign <slug>          # count a running campaign again from its first day
pipenv run python manage.py seed_campaign_dev --reset      # dev data from the local feed
pipenv run python manage.py seed_campaign_battles --reset   # the Battles tab's review battles, after it
pipenv run python manage.py test campaigns --settings=app.settings_test
```

`seed_campaign_dev` builds the campaign from real killmails already in the dev
database, then adds synthetic LP payouts shaped like the real notifications,
because the dev database has no character notifications of its own.
