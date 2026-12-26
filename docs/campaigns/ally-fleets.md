# Allied fleets

An allied FC (a pilot of another group who holds the **FC** role on a campaign, see `backend/campaigns/README.md`, but not the alliance feature `fleets.create`) can schedule fleets for that campaign on the website. Alliance FCs don't change anything: they schedule an alliance fleet and pick the campaign, as before.

**One rule set** lives in `backend/fleets/helpers/ally_fleets.py` (`can_host_for`). Everything else asks it.

## Who can do what

| | Allied FC (FC role, no `fleets.create`) | Alliance FC | Campaign manager / Strategic FC |
|---|---|---|---|
| Schedule an allied fleet | For campaigns they hold the FC role on, while scheduled, active or paused | No (`400`): they schedule an alliance fleet with the campaign | No: same as an alliance FC |
| Edit, delete | Their own, while they still hold the role | No | Yes |
| Copy | Their own | No | No |
| Send invite waves | No | Yes | Yes (with `fleets.create`) |
| Pick where it pings | No: the campaign decides | | Settings → Basics, needs `fleets.create` |

An allied fleet (`EveFleet.ally_fleet`) is strategic, non-strategic or training (never NPSI, never private), and stays with its campaign: it can't move to a tribe group or another campaign.

## How it works

- `POST /api/fleets` with `host_campaign_id` (instead of `audience_id`) creates it. `GET /api/fleets/campaign-hosts` lists the campaigns the pilot can host for; the form's reference endpoints (`/types`, `/locations`, `/voice-options`) open to them through `fleets/helpers/fleet_form_access.py`.
- **Audience, read live.** An allied fleet has no audience of its own. `EveFleet.effective_audience` returns its campaign's `ally_fleet_audience` each time it is read, so changing the setting moves fleets already scheduled. The #schedule message, the start ping, fleet visibility (`fleets.view`, `fleet_audience_q`) and the fleet lists all read it. Saving a change refreshes #schedule. Only a hidden-free audience can be picked, and only by someone with `fleets.create`.
- **#schedule without an audience.** With "Campaign channels only" an allied fleet still goes on the alliance #schedule while its campaign is scheduled, active or paused and not undisclosed (`on_schedule_without_audience` in `backend/fleets/helpers/ally_fleets.py`); it pings only the campaign's channels. A picked audience decides instead, as for any fleet: one kept off the schedule keeps its fleets off it.
- **Pings.** With an audience picked, the alliance start ping goes to its channel. Every campaign fleet also pings the campaign's own `fleets` channels (`backend/fleets/helpers/start_ping_router.py`, see [channel-forwarding.md](../notifications/channel-forwarding.md)): our coordination server and each coordinator's linked server when `fleets` is in `coordinator_scopes`. The fleet form previews that campaign ping and warns when it would reach no channel at all.
- **Limited viewers.** A pilot without `fleets.view_alliance` (Associate and Militia by default) sees an allied fleet only if they created it or are in its campaign (an Ally party, a campaign role or a coordinator). The campaign Fleets tab lists it whatever its audience; the hub list and the fleet page still apply the audience (`fleets.view`). A private fleet or a members-only group fleet stays hidden (`docs/tribes/tribe-publishing.md`).
- **Lists.** With no audience ("Campaign channels only") the fleet is listed on its campaign's Fleets tab, not on the alliance fleet hub.
- **Voice.** Pick Mumble or a Discord channel on the form as usual. Campaign pings carry the voice line and Join Voice Channel button; on another server a channel of ours is a link, not a mention. On Mumble, pilots listed as campaign allies get into that fleet's branch while the campaign is active, and the community channels (Lobby, Open 1-2, Fleet 1) the same as alliance members, and its creator is a commander (`docs/mumble-architecture.md`).
- **Auto-cancel.** When the FC can no longer host (their FC role is removed, the Discord role sync included, or the campaign leaves scheduled/active/paused), their allied fleets that haven't started are cancelled (`cancel_orphaned_ally_fleets`, from `campaigns/signals.py` after the transaction commits).
- **Numbers.** Allied fleets count for the campaign, but not in alliance metrics or FC leaderboards (`fleets.helpers.visibility.alliance_metric_fleets_q`).
- **SRP.** Off by default. `Campaign.ally_fleet_srp` (Settings → Basics) lets our pilots file SRP for losses on allied fleets; otherwise the SRP form refuses them, doesn't offer them as candidate fleets, and the fleet page offers no File.

## Website

- The fleet form's Host row lists each campaign as `campaign:<id>` (`frontend/app/src/helpers/fleet_hosts.ts`), with the campaign's art. With only one host it shows as a fixed line. Choosing it hides the audience, private-fleet and campaign pickers and the NPSI type. The campaign page's Schedule fleet (`?campaign_id=`) opens on that campaign, and Upcoming shows the button to allied FCs.
- The fleet page lets the FC in without `fleets.view` (the API decides), shows an **Allied fleet** tag (and **No SRP** when not covered), and gives campaign managers its manage menu through the API's `can_manage`.
