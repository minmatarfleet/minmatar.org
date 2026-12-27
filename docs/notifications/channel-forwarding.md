# Discord channel forwarding rules

One table says which Discord channel gets what: `DiscordChannelForwardingRule`
in `backend/discord/models.py` (issue #3556). A rule is an **event**, the
**owner** it belongs to, optional **filters** and a channel. What it may
receive is worked out when something is sent, never stored.

| Event | Posts | Kind |
| --- | --- | --- |
| `fleet_schedule` | One message with upcoming fleets | board, edited in place |
| `fleet_ping` | The fleet's start ping | one post per fleet |
| `timerboard` | One message with upcoming timers: a campaign's, or every timer for an alliance rule that names no campaign | board |
| `structure_intel` | New structures of a campaign | one post each |
| `timer_intel` | New timers of a campaign | one post each |
| `capital_ping` | Capital kills near Amamake | one post each |
| `amarr_fleet_ping` | Amarr fleets in the feed | one post each |
| `lp_buyback`, `buyback` | Order threads | one forum |
| `lp_conversion_alert` | The LP order digest | one channel |
| `recruiter_alert` | Applicants with exit history | one channel |

The last six are the alliance's own: no other owner and no filters. From
`lp_buyback` down only one channel may have the event, so those rules' key is
the event alone and picking another channel moves the rule
(`SINGLE_CHANNEL_EVENTS`). Readers ask `backend/discord/forwarding/lookup.py`
for the channel.
Ship haul requests still read their `receive_ship_haul_requests` switch.

## Who owns a rule, and what it gets

| Owner | Where it is set | Gets |
| --- | --- | --- |
| `alliance` | Django admin, alliance server only; an audience's ping channel on the fleet audience | alliance fleets; pings only for the audience or campaign the rule names |
| `corporation` | Corporation settings, Fleet pings (CEO and directors) | an alliance corporation: what the alliance gets; any other: the tribe groups it follows |
| `campaign_coordination` | the campaign's coordination settings | that campaign |
| `campaign_ally` | the campaign's Discord tab | that campaign, within `coordinator_scopes` |

Django admin also makes and changes corporation rules, and pauses any owner's
rule. A campaign's rules follow the channels picked in its settings, so admin
can only pause them. The six events a Discord channel switches on are changed
by its switches there, not by their rules. A pause belongs to the rule's channel: when the campaign or
corporation picks another one, the new rule isn't paused.

The owner is the ceiling and the filters (campaign, audience, tribe group, own
fleets only) only narrow it. The rules are pure functions in
`backend/discord/forwarding/matching.py`; `rule_problem` there says which rules
can't exist. Private and cancelled fleets never post. Standing fleets and gangs
are never on a schedule, but they ping when they start. An alliance rule for a
campaign also pings for a tribe group's fleet in it, when the fleet is open to
the alliance. Tribe group channels and corporation follows keep their own settings.

## Columns that are copied into rules

Campaigns, their linked servers and fleet audiences still keep their channels
in columns, a Discord channel its `receive_*` switches, and those are what
people edit. Every save copies them into rules
(`backend/discord/forwarding/mirror.py`, called from
`campaigns/services/forwarding_rules.py` and
`fleets/helpers/audience_rules.py`, and for the switches
`backend/discord/forwarding/channel_switches.py`). A campaign or linked-server
save with `update_fields` copies only when it names a channel or server column. No coordination server id means our own
server. A queryset `update()` skips the signal, so save the instance; the
15 minute beat also catches up any row that has a channel or a rule. The
columns go once no release reads them.

`DISCORD_FLEET_SCHEDULE_CHANNEL_ID` was copied once, by a migration. Changing
the setting does nothing now: edit the rule in Django admin.

## Boards

`discord.tasks.refresh_board(channel_id, event)` keeps one message per channel
and event (`DiscordBoard`), whoever owns the rules. The message is claimed
under a row lock and Discord is called outside it. Unchanged content is not
sent; a deleted message is posted again the next time the content changes; the
first post removes the bot's older board messages and nothing else. A finished
campaign's board is left as it was. The board with every timer shows only the timer's own
details, never a campaign's name or its notes on the structure. A schedule line
carries the fleet's objective where every rule on the channel is a campaign's, or
the fleet's audience is open to the alliance. Each app registers what its event shows in
`AppConfig.ready()` (`discord/forwarding/registry.py`), so `discord` imports
neither `fleets` nor `campaigns`.

The 15 minute `campaigns.tasks.refresh_campaign_boards` beat refreshes every
board, so fleets whose time has passed drop off.

## Pings

`fleets/helpers/start_ping_router.py` sends the start ping to every matching
rule's channel, the audience's among them. `DiscordPingSent` holds one row per
fleet and channel, written before the ping is queued, so no channel is pinged
twice. A shared channel gets the wording of the highest owner: alliance,
coordination, corporation, ally. Corporation channels get `@here` without
custom emoji. A fleet started with "Start now" pings campaign channels only. The
fleet form's preview lists the same channels.

## Who can see a corporation channel

After the hourly member pass, `discord/channel_exposure.py` reads each server
that has a corporation schedule or ping channel receiving alliance fleets.
Anyone with View Channel who isn't a linked alliance member (the server owner
included, bots not) gets a `DiscordChannelExposure` row, and superusers are
messaged once about each. Nobody is removed. A corporation may have posting
paused while anyone is flagged, and that pause removes the schedule message until
posting resumes. A pause set in Django admin keeps the message. A failed Discord
read changes nothing.

## The campaign Discord tab

It shows who linked each server, the newest post across its channels, and says
when one didn't arrive (`GET /api/campaigns/{slug}/discord-links`).
