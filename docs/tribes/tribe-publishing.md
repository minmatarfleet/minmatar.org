# Tribe publishing: posts, fleets and events from tribe groups

Tribe groups can publish posts, schedule fleets and create Discord events
without changing any existing alliance flow. Wireframes:
https://claude.ai/artifact/CwnsJFFeCWWgaNVo53Zr8g

This file is the contract every part of the build follows. If code and this
file disagree, fix one of them in the same change.

## Rules that must hold (regression = breaking one of these)

1. A fleet or post with no `host_group` behaves exactly as before: same
   lists, same visibility, same Discord messages, same metrics, same
   `#schedule` message byte for byte.
2. A members-only group item is never shown, listed, counted in alliance
   metrics, pinged or scheduled outside the group. Its existence may be
   revealed (the gate page names the group), its content may not.
3. Group fleets never ping `@everyone`. The ping that notifies members is
   the start ping from `EveFleet.notify_discord`, with the group's role. A
   group fleet may also send a **quiet pre-ping** so members know a fleet is
   coming, for better turnout (`send_discord_pre_ping`): the "Pre-ping
   quietly now" switch when scheduling, or the FC's Pre-ping button before
   fleet time. It goes to the group's channel (else its tribe's), mentions
   nobody and is sent as a Discord silent message (flag 4096), so nobody is
   notified. Alliance fleets still have no pre-ping controls on the site.
   A group may also post a silent **daily roundup** of its fleets in the
   next 5 days to the same channel, at an hour its chiefs pick. For fleets
   open to the alliance (rule 4), the roundup, the quiet pre-ping and the
   start ping are copied to each corporation channel the group's chiefs
   approved: silently, and the start ping with `@here` instead of the
   group's role (`docs/tribes/group-fleet-roundup.md`). A members-only
   fleet is never copied (rule 2).
4. "Open to the alliance" only makes a group fleet visible. Its ping still
   goes to the group's channel with the group's role.
5. Strategic fleets are alliance-only. A group fleet's type is
   non_strategic, training or npsi.

## Data model

### tribes.TribeGroup (new fields)

| field | type | default | meaning |
|---|---|---|---|
| `post_policy` | char `chiefs`/`chosen`/`members` | `chiefs` | who can post as the group |
| `fleet_policy` | same | `chiefs` | who can schedule group fleets |
| `event_policy` | same | `chiefs` | who can create group events |
| `post_publishers` | M2M User, blank | | chosen pilots for posts |
| `fleet_publishers` | M2M User, blank | | chosen pilots for fleets |
| `event_publishers` | M2M User, blank | | chosen pilots for events |
| `allow_alliance_posts` | bool | `True` | off: every group post is members only |
| `allow_open_fleets` | bool | `False` | publishers may open fleets to the alliance |
| `freight_contract_alerts` | bool | `False` | freight group only: post each new courier contract |
| `freight_daily_summary` | bool | `False` | freight group only: post the daily contract board |

Recon (`intel.scouts`, `intel.constants.INTEL_SCOUTS_CODE`) has no switch:
what FCs ask it to scout goes to its channel ([scouting](../fleets/scouting.md)).
Migration `tribes.0061_intel_tribe` seeds the Intel tribe and its Scouts group;
`tribes.0063_support_tribe` folds the group into the Support tribe as Recon.

The two freight switches are in the Discord section of the Settings tab,
shown and accepted only for the freight group (`supply.freighters`,
`freight.models.FREIGHT_TRIBE_GROUP_CODE`); the publishing API returns
`freight_notifications_available` for it. They post to the group's
effective channel and mention nobody (`freight/helpers/discord_posts.py`),
except an Urgent contract from a Fleet Commander or an Express contract,
which ping the group's Discord role:

- **New contract alerts**: after each 5-minute freight contract sync,
  `freight.tasks.announce_new_freight_contracts` posts an embed (route,
  issuer, reward, collateral, volume, expiry, ISK/m³) for each outstanding
  contract issued in the last two hours, labelled by kind (standard,
  corporation, express, or a red Urgent; `freight/helpers/contract_kind.py`).
  Only a Fleet Commander's URGENT contract is Urgent. A contract is Express
  when its reward reaches the Express quote, with or without the EXPRESS
  tag (`docs/freight/pricing.md`). Urgent and Express contracts ping the
  role, once. A contract on an alliance-only (shadow) route isn't posted,
  because the channel may be read from outside the alliance; an Urgent or
  Express one still pings, in a post that names no route, pilot or amount
  and links to the freight board. `freight.FreightContractAnnouncement`
  records each one so it is posted once; a post that fails is retried at the
  next sync.
- **Daily contract summary**: `freight.tasks.post_daily_freight_summary`
  (18:00 EVE time) posts outstanding and in-progress contracts as bullets,
  with totals at the bottom (volume and rewards waiting, collateral in
  transit, oldest waiting, overdue, delivered in the last 24 hours). It is a
  Discord silent message.
- **Preview**: `manage.py freight_discord_preview <discord user id>` DMs
  both posts, built from live contracts, without posting to the channel or
  marking anything announced (`--only new` or `--only daily` for one).

`discord_channel_id` already exists. The effective channel is
`group.discord_channel_id or group.tribe.discord_channel_id`.
The role mentioned is the group's auth group's `DiscordRole`
(`group.group.discord_group.role_id`), rendered `<@&role_id>`; its name is
the auth group name (e.g. `Tribe Group - Dreads`).

### fleets.EveFleet (new fields)

| field | type | default |
|---|---|---|
| `host_group` | FK TribeGroup, null, SET_NULL, related_name `hosted_fleets` | null |
| `open_to_alliance` | bool | False |
| `on_schedule` | bool | False |

A group fleet has `audience = None`.

### posts.EvePost (new fields)

| field | type | default |
|---|---|---|
| `host_group` | FK TribeGroup, null, SET_NULL, related_name `hosted_posts` | null |
| `members_only` | bool | False |
| `announced_at` | datetime, null | null |

`tribe_groups` (M2M, "Also show on groups") is unchanged.

### tribes.TribeEvent (new model, `tribes/models/tribe_event.py`)

`tribe_group` FK, `created_by` FK User (null), `title` (200),
`description` text, `starts_at`, `ends_at` (null), `recurrence`
(`none`/`weekly`/`monthly`, default `none`), `where_kind`
(`voice`/`place`), `voice_channel_id` bigint null, `voice_channel_name`,
`location` (200, blank), `members_only` bool, `announce` bool (default
True), `discord_event_id` bigint null, `interested_count` int (0),
`status` (`scheduled`/`cancelled`/`completed`, default `scheduled`),
`cancelled_at` null, `created_at`, `updated_at`.

`members_only` requires `where_kind == "voice"` (Discord shows location
events to the whole server). Monthly recurrence repeats on the same nth
weekday as `starts_at` (e.g. 2nd Saturday).

## Permissions (`tribes/helpers/publishing.py`)

- `is_active_member(user, group)`: active `TribeGroupMembership`.
- `can_publish(user, group, kind)` with kind `post`/`fleet`/`event`:
  `user_can_manage_group(user, group)` (superuser, chief, tribe chief,
  manage feature), or policy `members` and active member, or policy `chosen`
  and active member and in that kind's publishers.
- `publishable_groups(user, kind)`: active groups where `can_publish`.
- `visible_group_ids(user)`: groups the user is an active member of or can
  manage (all for superusers).
- Group fleet visibility: no host_group, or open_to_alliance, or
  host_group in `visible_group_ids`, or created_by user. Applied in
  `groups.helpers.feature_access.can_use_feature` for every fleet-scoped
  feature check (`fleet_hidden_from`, before the RESOURCE_MATCH scope and
  before the legacy-permission fallback, which would otherwise let
  `fleets.view_evefleet` holders through), so every single-fleet endpoint
  is covered, and as a queryset filter in every fleet list
  (`fleets.helpers.visibility.visible_fleets_q(user)`).
  Alliance metrics use `alliance_fleets_q()` (no host_group, or open).
- Limited viewers: an affiliated pilot without `fleets.view_alliance`
  (Militia and Associate by default) sees only fleets hosted by a group in
  `visible_group_ids`, fleets of a campaign they are in (an Ally party, a campaign role or a coordinator; never a private or members-only group fleet), open-to-the-alliance fleets of a group that forwards its
  posts to the corporation of their main (an approved follow that is still
  forwarding, `docs/tribes/group-fleet-roundup.md`), fleets they created, were invited to or flew in (any of their characters). Everything else is a 404 on every fleet route, and is left out
  of the lists, per-fleet metrics, the campaign Fleets tab, SRP candidate fleets
  and the fleet role guides. Strategic FCs and superusers are never
  limited; nor is anyone while the feature isn't wired to an affiliation.
  Discord channels, public past-fleet links and alliance-wide counts aren't
  affected.
- Schedule fleet buttons: the fleet pages show them to anyone with
  `fleets.create`, a publishable group or a campaign to host for
  (`helpers/fetching/fleet_scheduling.ts`).
- Group post visibility: not members_only, or host_group in
  `visible_group_ids`, or author.
- Editing a group post: its author, or anyone who can manage the group.
  Moving it out of the group makes it an alliance post, so that takes
  `posts.create` and being its author (or a superuser).

## API

`HostGroupRef` = `{id, code, name, tribe_id, tribe_name}`.

### Fleets

- `CreateEveFleetRequest` / `UpdateEveFleetRequest` gain
  `host_group_id: int | None`, `open_to_alliance: bool = False`,
  `on_schedule: bool = False`.
  - With `host_group_id`: needs `can_publish(..., "fleet")` (the
    `fleets.create` feature is not required); `audience_id` is ignored and
    stored as None; type `strategic` (or a campaign type) is a 400;
    `open_to_alliance` needs `group.allow_open_fleets` (400 otherwise);
    `on_schedule` is forced False unless open; `immediate_ping` sends the
    quiet group pre-ping (rule 3).
  - On `UpdateEveFleetRequest` the three fields default to null and are
    only applied when sent, so a PATCH that leaves them out keeps the
    fleet's flags. A group fleet is edited by its FC, a Strategic FC or a
    manager of the group. `host_group_id: null` moves a group fleet back to
    an alliance audience (needs `audience_id` and `fleets.create`).
- `EveFleetResponse` (and the v3 list items) gain
  `host_group: HostGroupRef | None`, `open_to_alliance: bool`,
  `on_schedule: bool`.
- `GET /api/fleets/v3` returns group fleets the viewer can see, and takes an
  optional `host_group_id` to list one group's fleets. It lists a fleet only
  when `GET /api/fleets/{id}` would show it: alliance fleets also pass the
  audience check (`groups.helpers.feature_access.fleet_audience_q`, the
  queryset form of the `resource_match` scope, lifted for holders of
  `fleets.view_evefleet` and skipped while `fleets.view` has another scope).
  The viewer always sees the fleets they created, hidden audience or not.
- `GET /api/fleets/types` and `GET /api/fleets/v2/locations` (the fleet
  form's reference data): `fleets.create`, or `can_publish(..., "fleet")`
  for at least one group (`fleets.helpers.fleet_form_access`). A pilot who
  can only host group fleets gets the group fleet types (non-strategic,
  training, NPSI). `GET /api/fleets/audiences` stays `fleets.create` only:
  group fleets have no audience.
- `GET /api/fleets/{id}` on a members-only group fleet the viewer can't see:
  `403 {detail: "members_only", host_group}` (`RestrictedResponse`). Other
  403s on this endpoint keep their `null` body.
- `POST /api/fleets/ping-preview` (`FleetPingPreviewRequest` = type,
  description, objective, location_id, audience_id, host_group_id) returns
  `FleetPingPreviewResponse` = `{channel_name, payload}`: the exact start
  ping payload, built by the same helper as `EveFleet.notify_discord`
  (`fleets.helpers.start_ping.build_start_ping`). `channel_name` is null
  when there is no channel. Needs `fleets.create`, or with
  `host_group_id` the group's fleet publishing right.
- Start ping for a group fleet: effective group channel, content = role
  mention, AUDIENCE line = group name. No channel → no ping.
- Pre-ping for a group fleet (`POST /api/fleets/{id}/preping`, creator only,
  or `immediate_ping` on create): effective group channel, empty content,
  `flags: 4096`, title "FLEET PRE-PING". No channel → 400 "The group has no
  Discord channel, so nothing was posted." A start without an in-game fleet
  posts nothing; the site says to create the fleet in EVE first, then click
  Start fleet again.
- `#schedule`: alliance part unchanged. If there are upcoming group fleets
  with `open_to_alliance and on_schedule`, append:

  ```
  ### Tribe fleets
  - <emoji> 2026-10-27 23:30 EVE (<t:...>) Casper Sullivan · [Dreads](<group page url>) (Capitals) · Dread op
  -# Open to the alliance: message the FC or apply on the group's page.
  ```

  Omitted entirely when empty. The last part is the fleet's objective (or
  its doctrine name; left out when neither is set). Lines that would take
  the message past Discord's 2000 characters collapse into one
  `…and N more` line. Group page URL:
  `/alliance/tribes/<tribe_id>/<group_id>/`.
- Fleet metrics, FC metrics and results exclude group fleets that are not
  open to the alliance. So does every "fleets led" number
  (`fleets.helpers.metrics.led_fleets`) and the survey recent-fleets list.

### Posts

- `GET /api/blog/posts` and `GET /api/blog/posts/{id}` use optional auth and
  hide members-only posts the viewer can't see (detail: `403 {detail,
  host_group}`).
- `tribe_group_id` on the list returns posts hosted by the group or tagged
  with it.
- List and detail responses gain `host_group: HostGroupRef | None` and
  `members_only: bool`.
- Create/update requests gain `host_group_id: int | None`,
  `members_only: bool = False`, `announce: bool = False`. A group post needs
  `can_publish(..., "post")`; when the group has
  `allow_alliance_posts = False` the post is stored members only. When a
  group post is first published with `announce`, the bot posts the title and
  link in the group's channel with the role mention (once; `announced_at`).
  The create request's `host_group_id` replaces the `posts.create` check.
  On `UpdateEvePostRequest` the three fields default to null and are only
  applied when sent. A post with no host group is never members only.
  Group posts are edited and deleted by their author or a manager of the
  group (no `posts.edit`/`posts.delete` needed), but only the author or a
  superuser can turn `members_only` off (403); alliance posts keep the
  old rules. The list's `x-total-count` counts the posts the viewer can
  see. Announcement text: `<@&role> New post from <group>: **<title>**`
  and the post link on the next line.

### Tribe groups

- `TribeGroupSchema` gains viewer flags `is_member`, `can_post`,
  `can_schedule_fleets`, `can_create_events`, and `allow_alliance_posts`,
  `allow_open_fleets`, `effective_discord_channel_id`, `discord_role_name`.
- `GET /api/tribes/groups/{group_id}/publishing` (managers):
  `TribeGroupPublishingSchema` = policies, publisher lists
  (`[{character_id, character_name}]`), the two allow flags,
  `discord_channel_id`, `effective_discord_channel_id`,
  `effective_discord_channel_name`, `discord_role_name`.
- `PATCH` same path with `TribeGroupPublishingPatch` (all optional):
  policies, `*_publisher_character_ids`, allow flags, `discord_channel_id`.
  Chosen publishers must be active members (400 otherwise);
  `discord_channel_id` must be a guild text channel when the channel list
  can be fetched, and `null` clears it back to the tribe's channel. Only
  superusers may change it (403; `can_link_channel` says who may).
- `GET /api/tribes/publishable-groups?kind=post|fleet|event`:
  `[PublishableGroupSchema]` = HostGroupRef + `member_count`,
  `allow_alliance_posts`, `allow_open_fleets`.
- `GET /api/tribes/discord-channels?kind=text|voice` (`voice`: anyone who
  can manage a group or publish events for one; `text`: group managers only,
  and for anyone but a superuser just the channels their own groups post in): `[{id, name, type}]`, voice
  includes stage channels, cached 10 minutes; 503 when Discord can't be
  reached, so the event form shows its "channels did not load" warning
  instead of an empty list. (`DiscordChannelSchema`; checked
  as "can publish events for some active group", which managers always
  can).

### Events

- `GET /api/tribes/groups/{group_id}/events`: upcoming events plus ones
  cancelled in the last 24 hours, members-only filtered by visibility.
- `POST /api/tribes/groups/{group_id}/events` (`can_publish event`):
  `TribeEventCreate` = title, description, starts_at, ends_at,
  recurrence, where_kind, voice_channel_id, location, members_only,
  announce. The same group, title and start sent again within a minute
  (a double click) returns the event already made instead of a second one,
  so Discord gets one event and one announcement; the form also disables
  its submit button while it posts.
- `PATCH /api/tribes/events/{event_id}` and
  `POST /api/tribes/events/{event_id}/cancel`: creator or group manager.
- `TribeEventSchema`: all fields above plus `tribe_group: HostGroupRef`,
  `discord_event_url` (`https://discord.com/events/<guild>/<id>` or null),
  `can_manage`.
- Discord: the bot creates a guild scheduled event (privacy GUILD_ONLY;
  stage channel → entity_type 1, voice → 2, place → 3 with
  `entity_metadata.location` and a required end time; recurrence via
  `recurrence_rule`). Description starts `Hosted by <group>.` Create, edit
  and cancel go through Celery tasks after commit. A periodic task reads
  `user_count` back into `interested_count`. Announcement in the group
  channel: role mention, one line, the event link. The bot needs the
  Manage Events permission.
- Validation: the start is in the future, the end (if any) after it; a
  voice event needs a voice or stage channel (checked against the guild's
  channel list when it can be fetched, which also fills
  `voice_channel_name`); a place event needs `location` and `ends_at` and
  can't be members only. `PATCH` takes `TribeEventPatch` (any of the
  create fields except `announce`; `ends_at`/`voice_channel_id` may be
  nulled) and only on scheduled events. The list takes optional auth and
  also shows members-only events to their creator.
- `TribeEventSchema` also carries `recurrence_label` ("Every 2nd Saturday
  of the month"), `where_label` and `created_by` (`CharacterRefSchema`).
- Announcement text: `<@&role> **<title>** · <t:start:F> (every …) ·
  <where>` then the event link on its own line, posted once the Discord
  event exists.
- `POST /api/tribes/groups/{group_id}/events/announcement-preview`
  (`can_publish event`, body `TribeEventCreate`, same validation) returns
  `TribeEventAnnouncementPreview` = `{channel_name, content,
  event_preview: {title, starts_at, where_label, recurrence_label}}`,
  built by the same helper as the real announcement; `content` is null
  when `announce` is off or there is no channel, and the event link is
  `https://discord.com/events/<guild>/new` until Discord creates it.
- `sync_tribe_event_interest` (beat, every 15 minutes) copies
  `user_count`, moves a recurring event to Discord's next occurrence,
  completes one-off events once they end (start + 2 hours without an end
  time) and recurring ones whose Discord event is gone.

Discord ids in the new response fields (`DiscordChannelSchema.id`,
`effective_discord_channel_id`, the publishing schema's channel ids,
`voice_channel_id`, `discord_event_id`) are strings, because Discord
snowflakes don't fit a JavaScript number and the pickers send them back.
Requests accept them as numbers or digit strings. The existing
`TribeGroupSchema.discord_channel_id` stays a number.

## Launch data migrations (Discord is the source of truth)

1. The audience on channel `1064548000397021224` named `#warzone-pings` is
   renamed `#pings`.
2. Groups with no `discord_channel_id` are linked to their channel in the
   Tribes category, matched by the slug after the tribe prefix (supply.*,
   the older industry.*, or pulse.*: technology, readiness, thinkspeak and
   fleet-commanders are `pulse.` groups):
   mining 1450351308027592715, freighters 1465125012901203983, market
   1490366732458528981, planetary-interaction 1480262027485380659,
   technology 1174095095537078312, readiness 1391028680934822018,
   thinkspeak 1172908092573360149, fleet-commanders 1475181633232437408.
   `#production` belongs to the Production group (`supply.production`)
   and is still set by hand: the channel id was never recorded here.
   Capitals groups keep the `#capitals` tribe fallback.

## Website

Group page `/alliance/tribes/<tribe_id>/<group_id>/`, tab order: About,
Requirements, Guides, Activity, Members, Fleets, Events, Posts (was
Propaganda; `#propaganda` aliases to `#posts`), Settings (managers only).
A tab shows only when it has something or the viewer can add to it.
Activity shows only for groups we track (`TRIBE_ACTIVITY_BY_CODE` in
`frontend/app/src/helpers/tribe_activity.ts`): Recon, for one, has no tab until
there is something to measure.
**Schedule fleet**, **Create event** and **Create post** sit at the top of their
own tabs (`TribeGroupCreateButton`) for anyone with that `can_*` flag. A kind
switched off for the group (`posts_enabled`, `fleets_enabled`,
`events_enabled`) is off for its chiefs too, and its tab is hidden. The top of
the page only has **Submit application** (or the pilot's membership) and, for
chiefs, **Invite members** ([tribe-invitations.md](tribe-invitations.md)).

| Page | URL |
|---|---|
| Post editor | `/alliance/propaganda/new/editor?host=<group_id>` |
| Fleet form | `/fleets/add/?host=<group_id>` |
| Event form | `/alliance/tribes/<t>/<g>/events/new` |
| Event edit | `/alliance/tribes/<t>/<g>/events/<id>/edit` |
| Fleet history for a group | `/fleets/history/?group=<group_id>` |

Components (frontend/app/src/components/blocks/): `TribeGroupChip`,
`VisibilityTag`, `HostPicker`, `PostTile`, `MembersOnlyGate`,
`TribeEventRow`, `EventWherePicker`, `DiscordEmbedPreview` (+
`frontend/app/src/pages/partials/discord_preview_component.astro`). Extended: `Tag` (outline
variant), `SectionTabs` (overflow tabs go into a More menu), `FleetScheduleRow`,
`FleetSpotlight`, `FleetHistoryRow` (host strip),
`FleetFeedItem`, `FleetForm`, the post editor, `PostItem`, desktop
`render_fleet`.
