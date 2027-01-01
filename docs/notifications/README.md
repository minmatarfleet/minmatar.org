# Notifications

Multi-channel, preference-gated notifications for minmatar.org.

## Channels

| Channel | Transport | Sender |
|---------|-----------|--------|
| `web` | Browser Web Push | Backend `pywebpush` + VAPID keys |
| `discord` | Direct message | Discord bot (`DISCORD_BOT_TOKEN`) |
| `eve_mail` | ESI mail | **BearThatCares** (`NOTIFICATIONS_EVE_MAIL_CHARACTER_ID`, default `634915984`) |

Discord **channel** broadcasts (fleet pings, structure alerts, etc.) are outside this system.
They still never run inside a web request; see [Discord outside notifications](#discord-outside-notifications).

## Concepts

- **Registry** — notification types are defined in code (`notifications.registry`), grouped by feature (e.g. `industry`).
- **Channel preferences** — per user × type × channel enablement (`NotificationPreference`). Missing row → type defaults.
- **Topic subscriptions** — for broadcast types only: opt into the *audience* (`NotificationTopicSubscription`), separate from how you receive messages.
- **Delivery** — `notify_users` / `notify_user` create `NotificationDelivery` rows and enqueue Celery `deliver_notification`. Discord and Eve mail are never sent inline in HTTP handlers.
- **Rate limits** — Redis token buckets for Discord DMs and Eve mail (cluster-safe). A Discord DM spends two tokens (open the channel, then send), so the default 2 tokens/second is one DM per second. Fan-out is spaced at 1.5× that refill time. A local bucket denial keeps retrying for 15 minutes and does not use the 8-try failure budget. Other transient errors still stop after 8 tries.

## Settings

- `NOTIFICATIONS_EVE_MAIL_CHARACTER_ID` (default BearThatCares)
- `NOTIFICATIONS_DISCORD_DM_RATE_PER_SECOND` (default `2`)
- `NOTIFICATIONS_EVE_MAIL_RATE_PER_SECOND` (default `0.5`)
- `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY` / `VAPID_CONTACT` (backend send; frontend still needs the public key for service-worker registration)

Web push is off until `VAPID_PRIVATE_KEY` is set: the web channel is not enqueued, so a missing key does not leave a skipped delivery. To turn it on, generate a key pair (`npx web-push generate-vapid-keys`), set all three variables on the backend (`VAPID_CONTACT` is a `mailto:` address), and set the same public key on the frontend.

## APIs

- `GET/PUT /api/notifications/preferences`
- `POST/DELETE /api/notifications/topics/{type_key}`
- `POST /api/notifications/deliveries/{id}/ack` — Mark as read (body: `{ "discord_user_id": <snowflake> }`). Delivery owners or staff/bot service tokens only.
- `POST /api/notifications/deliveries/{id}/feedback` — Was this helpful?, or Yes / No (body: `{ "discord_user_id", "helpful", "comment" }`). Same rules as ack; answering again replaces the answer.
- `GET/POST /api/notifications/deliveries/{id}/form` — the questions on a form DM with the saved answers, and saving them (`discord_user_id` in the query, or body `{ "discord_user_id", "answers" }`). Same rules as ack.

## Discord Mark as read

Discord DMs are sent as **embeds** with an author line for the product area
(e.g. `Industry`), so pilots can tell what kind of ping it is at a glance.
Each DM also includes a **Mark as read** button (`custom_id`: `notif_ack:{delivery_id}`), unless the payload carries its own `discord_components` (tribe invites, the Review link on tribe applications). On click the bot:

1. Calls `POST /api/notifications/deliveries/{id}/ack` with the clicker's Discord snowflake
2. Deletes the DM if ack succeeds

Delivery status becomes `read` and `read_at` is set. Message ids are stored on `NotificationDelivery` when the DM is sent.

## Was this helpful?

A type registered with `ask_helpful=True` gets a **Was this helpful?** button on its Discord DMs
(`custom_id`: `notif_helpful:{delivery_id}`), so any notification can ask whether it was useful. The button joins
Mark as read, or the last row of the type's own buttons with room (never a row holding a select), else a row of its
own (`with_helpful_button` in `backend/notifications/discord_buttons.py`). On click the bot
(`bot/app/notifications/helpful.py`) opens a form with Yes/No and an optional comment (500 characters), answers "Saved. Click the button again to change it.", then
calls `POST /api/notifications/deliveries/{id}/feedback`. Each delivery keeps one answer
(`NotificationFeedback`); answering again replaces it. Answers are in the admin under **Notification feedback**,
filtered by type and answer. Mark as read deletes the DM, and the question with it.

## Yes and No

A type registered with `ask_yes_no=True` asks its message as a question: its Discord DMs carry **Yes** and **No**
buttons (`custom_id`: `notif_yes:{delivery_id}`, `notif_no:{delivery_id}`) instead of Mark as read, so the question
isn't deleted unanswered (`yes_no_components` in `backend/notifications/discord_buttons.py`). On click the bot
(`bot/app/notifications/yes_no.py`) saves the answer through the same `POST /api/notifications/deliveries/{id}/feedback`
(no comment) and answers privately; clicking the other button changes it. The answer is the delivery's
`NotificationFeedback` row, with `helpful` holding yes or no. A type can name its buttons (`yes_no_labels`) and act on
each answer (`on_answer(delivery, says_yes)`, which returns what the bot tells the pilot): cyno requests do both
(`backend/notifications/types/jumps.py`). The alliance assistant reads it with `get_dm_answer`
(`docs/auth/agent-discord-access.md`).

## Forms

A type registered with `ask_form=True` asks up to five written questions. Its DMs carry an **Answer** button
(`custom_id`: `notif_form:{delivery_id}`) instead of Mark as read (`form_components` in
`backend/notifications/discord_buttons.py`). The questions are in the delivery's payload as
`form: [{"label", "description"}]`, within Discord's limits (45 and 100 characters). On click the bot
(`bot/app/notifications/forms.py`) loads them with `GET /api/notifications/deliveries/{id}/form`, opens a pop-up with
one text box each (1,000 characters, filled with any saved answer), and saves with a `POST` to the same path. Every
question can be skipped, but not all of them. Each delivery keeps one `NotificationFormResponse`; answering again
replaces it. Answers are in the admin under **Notification form responses**, and the alliance assistant reads them
with `get_dm_answer` (`docs/auth/agent-discord-access.md`).

## Link button

A payload with `discord_link: {"label", "url"}` gets a link button (for example "Open Dreads") first in the Mark as
read row, so the pilot can open what the DM is about and still dismiss it (`with_link_button` in
`backend/notifications/discord_buttons.py`). A type that sets its own `discord_components` replaces Mark as read
instead. On a `ask_yes_no` question the link button goes first, before the two answers.

## Types for a feature not everybody has

`needs_feature="idle_assets.view"` on a registration hides the type from the preferences of pilots without that pilot feature, so a hidden feature doesn't show there.
It doesn't stop a message: the sender checks who may get one.

## Registered types

| Key | Who gets it | Channels (default) |
|-----|-------------|--------------------|
| `industry.*` | Industry order participants | see [Industry orders](industry-orders.md) |
| `industry.refining.asked` | A member with "Refine for others" on, when another member asks them from the [build planner](../industry/build-profit.md): the pilot's own words, at most ten an hour each | Discord (on) |
| `industry.plan.ready` | The pilot, once a step, when the jobs of their [saved build plan](../industry/build-profit.md#saved-plans) are ready and its switch is on | Discord (on) |
| `campaigns.coordinator_invited` | The owner of a character invited to a campaign, by role or as a coordinator ([campaigns](../../backend/campaigns/README.md#eve-mail-to-people-not-on-the-site)). A character nobody on the site owns is mailed directly instead ([EVE mail](eve-mail.md)) | Discord (on), Web (on) |
| `dual_citizens.flagged` | A pilot, once, when they are flagged as a [dual citizen](../dual-citizens.md) | Discord (on) |
| `dual_citizens.not_one` | Their CEO, once for each flag, when the pilot says they aren't one, in their own words | Discord (on) |
| `fleets.closed` | The FC, when tracking stops | Web (on), Eve mail (on) |
| `fleets.cancelled` | Each pilot who signed up for a fleet on the site, once, when the FC cancels it (`fleets/helpers/cancel_notice.py`, Fleet page button). Never sent before a fleet | Discord (on) |
| `fleets.ships_picked` | Each pilot who said I'm coming before the fleet had ships, once, when the FC picks them (`fleets/helpers/coming.py`, Pick your ship button) | Discord (on) |
| `fleets.media_request` | The pilot who shared a fleet video, the FC and the media team, when a pilot in it asks to be muted or removed (`fleets/helpers/media.py`) | Discord (on) |
| `fleets.scout_report` | The fleet's FC, for each report Recon sends on what the FC asked them to watch (`fleets/helpers/scouting.py`, [scouting](../fleets/scouting.md)) | Discord (on) |
| `fleets.scout_reminder` | Each scout holding a request, 30 minutes before the fleet forms up, when they sent no Local for it in the last 30 minutes (`fleets/helpers/scouting_post.py`, [scouting](../fleets/scouting.md)) | Discord (on) |
| `fleets.log_link` | A pilot on a phone who asks for the link to a fleet's combat log form, to open on their PC | Discord (on) |
| `freight.ships.moving` | The pilot whose ships move by capital ([ships](../freight/ships.md)): booked, send it again, not sent, moved or cancelled run, accept it there, room again | Discord (on) |
| `freight.ships.run` | A hauler: their offer was approved or declined, a pilot booked | Discord (on) |
| `freight.ships.wanted` | Capital pilots on the Ships list, when a pilot waits for a hauler, at most once a day for each route | Discord (on) |
| `freight.ships.check` | Freight managers, when a new hauler's first offer waits for them | Discord (on) |
| `market.ship_orders.buyer` | A pilot who ordered ships ([ship orders](../ship-orders.md)): taken, given back, ready to accept, released, nobody took it | Discord (on) |
| `market.ship_orders.supplier` | Pilots who can supply, when ships are ordered; and an order's supplier: contract problem, accepted, cancelled, released | Discord (on) |
| `assets.ship_ask` | A pilot whose idle ship a CEO, director or executor wants at staging ([idle assets](../idle-assets.md)): I'll move it / Keep it there, or I'll sell it on the page. Never names a place. Three a week at most | Discord (on) |
| `assets.item_ask` | A pilot who has items our fitting orders need, asked the same way: I'll sell them / Keep them | Discord (on) |
| `assets.export_offer` | A pilot with idle ships a freighter pilot offers to buy ([idle assets](../idle-assets.md)): how much for how many, and See the offer. Never names a place. Two a week at most | Discord (on) |
| `srp.fleet_denied` | The pilot whose SRP request the fleet's FC rejected, with the FC's reason (`srp/helpers.py`) | Web (on), Discord (off, opt-in) |
| `assistants.request_waits` | The people who approve that area, when a pilot's assistant asks for changes that need it (Review button to the request) | Discord (on), Web (on) |
| `assistants.request_answered` | The pilot who asked, when it is approved (with what was left out), turned down or expires | Discord (on), Web (on) |
| `assistants.action_stopped` | Every superuser, when three changes to one assistant action were undone in a day and it was set to need approval (See the switches button) | Discord (on), Web (on) |
| `tribes.membership_requested` | Every timezone chief of the tribe group, when a pilot applies (Review button to the group's members page) | Discord (on), Web (off) |
| `tribes.membership_approved` | The pilot, when a chief approves their application, with the chief's note (the group's default unless edited); Open group button before Mark as read. On by default: it answers what the pilot asked ([membership review](../tribes/membership-review.md)) | Discord (on), Web (off) |
| `tribes.membership_declined` | The pilot, when a chief declines their application: the reason, the chief's message and the date they can apply again | Discord (on), Web (off) |
| `tribes.goal_proposed` | The tribe chief and group chiefs of the Mining group, when a goal is proposed for next month (or for the current one, if it has none); the interim chief when nobody leads (Review button to the group's Settings) | Discord (on), Web (off) |
| `tribes.invited` | A pilot a chief invites to a tribe group (Open invite / Decline buttons) | Discord (on), Web (on) |
| `tribes.invite_answered` | The inviter, when the pilot joins or declines | Discord (on), Web (off) |
| `agent.direct_message` | A member an officer messages through the alliance assistant (`docs/auth/agent-discord-access.md`) | Discord (on) |
| `agent.permission_request` | A member an officer asks a yes or no question through the alliance assistant, such as permission to share their clip (Yes / No) | Discord (on) |
| `agent.feedback_form` | A member an officer sends a few written questions through the alliance assistant (Answer opens a Discord form) | Discord (on) |
| `agent.sign_in` | The pilot, every time an AI assistant signs in as them ([agent-pilot-sign-in](../auth/agent-pilot-sign-in.md)) | Discord (on) |
| `recruitment.lead` | A corporation's CEO, when the recruitment scout routes a pilot to them and the person running it says send (Was this helpful?) | Discord (on) |
| `community.status_changed` | A pilot, when an officer on their corp's Members tab promotes them off trial, puts them on leave (names the CEO; says the trial is paused when it was one) or takes them off leave (`alliance/helpers/status_notice.py`). Every notice names the pilot's own alliance corp, even when another corp's tab made the change, and falls back to the tab's corp when their main isn't in one. Once per status history row. Alumni keep their own DM; the admin CSV upload and automatic affiliation changes send nothing | Discord (on) |
| `corporations.discord_added` | The CEO of a corporation that another one added to its Discord, to accept in Settings › Discord (#4236, `backend/discord/guild_corporations.py`); its directors when the CEO isn't on the site. At most once a day per server. Not sent when one person leads both | Discord (on) |
| `corporations.discord_invite` | A corporation member who isn't on its Discord server, when the CEO, a director or a superuser invites them from Settings › Discord server (#3639, `eveonline/helpers/corporations/discord_member_invites.py`). At most once per pilot per corporation every 7 days. Join server links the corporation page, which holds the live invite; Mark as read sits beside it | Discord (on) |
| `tribes.external_guild_cleanup_failed` | The group's chiefs, once, when the bot can't kick a pilot who left the group from its own Discord server (only when the binding has no alert channel, or posting there fails). The chiefs' `external_guild_cleanup` task stays open until the pilot is removed | Discord (on), Web (off) |

## Discord outside notifications

Some Discord traffic is not a per-member notification: channel pings, forum
threads, and a few DMs whose sender needs the result straight away or whose
message carries buttons the notification embed cannot. Rules for those:

- **Never call Discord inside a web request.** `DiscordClient` retries rate
  limits with backoff, so one inline call can hold a web worker for minutes.
  Build the message in the handler and queue it with `discord.outbox`
  (`queue_dm`, `queue_channel_message`, or `on_commit_enqueue` for your own
  task). The worker sends it after the transaction commits; failures are
  logged and dropped, as the inline sends were.
- **Person-directed DMs go through `notify_user`** unless there is a reason
  not to. The reviewed exceptions are listed, with reasons, in
  `backend/discord/test_request_path_guard.py` (`SEND_DM_ALLOWLIST`): cyno
  assignments, NPSI action DMs, missing-signup nudges, Reddit CEO DMs,
  external-guild join links and doctrine digests.
- `discord/test_request_path_guard.py` fails if an endpoint, router, view or
  admin module calls Discord directly, or if a new module sends DMs.
- **Error alerts:** `discord.helpers.notify_technology_team(location, detail)`
  is the one helper for posting an error nudge to the technology team. It
  never raises. Log the exception itself first (`logger.exception`) so
  Sentry has the traceback, and alert once per run, not once per item.

## Docs in this folder

- [Adding a notification](adding-a-notification.md)
- [Industry orders](industry-orders.md)
