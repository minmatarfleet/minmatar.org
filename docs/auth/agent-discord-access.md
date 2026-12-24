# Agent access to Discord

Superusers can also reach these tools by signing in as themselves with the admin scope, instead of with a key: see [agent-pilot-sign-in.md](agent-pilot-sign-in.md).

Claude (in cloud sessions, or Claude Code on a PC) reads and posts in the Discord servers the bot is in through
an MCP endpoint on the backend. The bot token never leaves production: the agent holds an **agent key** that
works only on this endpoint, and the backend makes each Discord call itself, through a fixed set of tools.

Code: `backend/agent_access/`. Endpoint: `POST https://api.minmatar.org/api/agent/discord/mcp`
(`agent_access/views.py`), MCP over Streamable HTTP with JSON responses and no sessions. The same keys can be given
ESI access for chosen characters: `docs/auth/agent-esi-access.md`. They also read Reddit: `docs/auth/agent-reddit-access.md`.

## What the agent can do

| Tools | Rule |
| --- | --- |
| `list_servers`, `list_channels`, `get_channel_info`, `list_active_threads`, `list_archived_threads`, `read_messages`, `get_message`, `get_attachment`, `search_members`, `get_member`, `list_roles` | Reads, on every server the bot is in, except blocked servers and channels |
| `send_message`, `add_reaction` | Writes: only in a channel with a post target or a #help ticket thread, with a key that may write, within the rate limits. A superuser's admin sign-in ([agent-pilot-sign-in.md](agent-pilot-sign-in.md)) may post in every channel of a server that has any post target, read blocks still applying. `send_message` takes text (2000 characters), embeds (up to 10: title, description, url, color, timestamp, author, footer, image, thumbnail, fields; Discord's limits), or both |
| `create_thread` | A write, under `send_message`'s rules for the parent channel: opens a thread, private by default, adds up to 10 people and posts an opening message (see below) |
| `add_thread_members` | A write, under `send_message`'s rules for the thread: adds up to 10 people to it |
| `close_help_ticket` | A write, under the same rules, for #help ticket threads only: posts a closing notice with the reason, archives and locks the thread, and marks its `HelpTicket` closed (like the ticket's Close button) |
| `find_corporation_ceo` | A read: the CEO of a FL33T or BUILD corporation (name, ticker or id), and whether they linked Discord on the site. Reads the site's corporations, never ESI. An ambiguous name or ticker is refused with the candidates |
| `send_direct_message` | A write: a DM to a member who linked Discord on the site, with any key that may write (see below) |
| `get_dm_answer` | A read: the recipient's Yes / No on a DM this key sent (by `delivery_id`), their Was this helpful? answer, or their answers to a feedback form. Never reads DM channels |

#help ticket threads are postable without a post target: the threads under `DISCORD_HELP_CHANNEL_ID` (backend
env, the same variable the bot uses to open tickets; default the Minmatar Fleet #help channel). #help itself,
where the ticket panel lives, is not. A read block on #help or its category still blocks them, and
`writes_enabled` still switches them off. A ticket the agent closes records the key's name in its close reason and
the key's creator as *closed by*.

There are no tools for bans, kicks, webhooks, invites or deletes, so the bot's other rights (Administrator on some servers) are
out of the agent's reach. A key has no tool for channels or roles either; a superuser's own sign-in does ([below](#channels-and-roles)). `send_message` never pings
`@everyone`, `@here` or roles; it pings only the users passed in `mention_user_ids`.

### Channels and roles

A superuser's admin sign-in ([agent-pilot-sign-in.md](agent-pilot-sign-in.md)) can set up the **main Minmatar Fleet server**
(`DISCORD_GUILD_ID`), and no other. Agent keys aren't offered these tools, because they also run without a person there. Code:
`backend/agent_access/server_tools.py`. BearThatCares, Dec 24, 2026: assistants create and edit channels, and "deleting channels and
stuff needs a human".

| Tool | What it does |
| --- | --- |
| `get_channel_settings` | One channel's settings, and what each role or member may do there |
| `create_channel` | A text, voice, stage, forum or announcement channel, or a category. In a category it starts with the category's permissions; `private` hides it from everyone, also from who the category lets in |
| `edit_channel` | Name, topic, category, position, slowmode, age limit, voice limit. Permissions stay, also when it moves |
| `set_channel_permissions` | What one role or member may see and do in a channel. Rights that aren't named stay. Channels that have the same permissions as their category change with it (Discord syncs them): the tool lists them and needs `synced_too`, and refuses when one is read-blocked |
| `create_role` | A role without any rights |
| `edit_role` | A role's name, color, and whether it is shown apart. The name of a role the site gives out changes on the site |

- **Nothing deletes**, and there is no tool to give someone a role.
- **No moderator's right can be handed out**: the list is `server_tools.PERMISSIONS`. Managing channels, roles, messages or threads,
  kicking, banning and pinging everyone are set by a person on Discord, because whoever has them can delete. A new channel in a category does copy what the category gives, moderators' rights included.
  Letting anyone ping a role, and renaming a role that has more than a member's rights, are also a person's.
- An edit answers with the values before and after. Discord's own audit log names the superuser's sign-in.
- The edits carry `destructiveHint`, so an app asks the person before each one unless they told it not to.
- `writes_enabled`, the write limits and the read blocks apply. Creating a second channel or role with the same name is refused.
- When Discord never answers, the tool says it may be done and where to look first.

### Creating threads

`create_thread` (`backend/agent_access/thread_tools.py`) opens a thread under a text channel, or a public one under an
announcement channel. The channel needs a post target with *include threads* on (a superuser's admin sign-in: any
channel of a server with a post target), and read blocks, `writes_enabled` and the write limits apply.

- Threads are private unless `private` is false. Only the people added and the server's moderators (Manage Threads)
  see a private thread, and only moderators can add more people. A private thread needs at least one person in
  `member_user_ids`.
- Discord adds only people who are in the server and can see the parent channel. The bot needs **Create Private
  Threads** or **Create Public Threads** there, and **Send Messages in Threads** for the opening message.
- Once the thread exists, the call succeeds and says what didn't work: `not_added` lists each person with the reason,
  and `message_error` why the opening message failed. Don't create the thread again: `add_thread_members` adds
  whoever is missing, and `send_message` posts in it. When Discord never confirms the thread, the call fails and says to
  look for it with `list_active_threads` first.
- The opening message pings only people who were added, and only where it contains their `<@id>`.
- A thread archives after a week without messages; a new message reopens it.
- When Discord is slow, no one more is added after 12 seconds and no message is started after 20, so the call answers
  before the web worker's 30-second limit.
- `add_thread_members` works wherever `send_message` does, #help ticket threads included; whoever is added can read
  the whole thread. On Discord, a `send_message` that pings someone in a private thread can also add them to it.
- Like DMs, `create_thread` and `add_thread_members` are not in `.claude/settings.json`'s allow list, so each call needs
  a person's approval in the session.

### Direct messages

`send_direct_message` (`backend/agent_access/dm_tools.py`) works with every key that may write (**can send DMs** is on for every key, existing ones included),
`writes_enabled`, the per-key write limits, and `dms_per_day` (20 by default). It reaches only people who linked
Discord on my.minmatar.org; there's no way to DM anyone else.

- The DM goes out through the notification framework (`notify_user`), as the type `agent.direct_message`, or
  `recruitment.lead` for `kind: recruitment_lead`, `agent.permission_request` for `kind: permission_request`, or
  `agent.feedback_form` for `kind: feedback_form`. So the bot's DM pacing, retries and the delivery row apply, and
  a pilot who turns the type off in their notification settings gets nothing (the tool says so). The worker sends
  it within seconds of the call; if the pilot's DMs are closed, the delivery is marked skipped.
- Every DM ends with a line naming who the assistant sent it for: the key's creator, else the key's name.
- `dedupe_key` (a thread URL, say) makes it once only: a repeat returns `already_sent` with the first delivery. `dms_per_day` counts
  messages actually sent, so a repeat doesn't use it up.
- `recruitment.lead` DMs carry the **Was this helpful?** button (`docs/notifications/README.md`).
- `kind: permission_request` asks the message as a question (write it so Yes or No answers it, e.g. "May we post your
  clip on our YouTube, credited to you?"). The DM gets **Yes** and **No** buttons instead of Mark as read. The
  recipient's click is saved against the delivery, and `get_dm_answer` with the `delivery_id` the send returned says
  `answered` and `answer` (`yes` / `no`), only for DMs the same key sent. They can change their answer, so read it
  again before acting on an old one. `read_messages` still refuses DM channels.
- `kind: feedback_form` with `questions` (one to five, each a `label` up to 45 characters and an optional `description`
  up to 100) sends the message with an **Answer** button that opens those questions in a Discord pop-up. `get_dm_answer`
  then gives `answered` and `answers`, one `{question, answer}` each, empty for a question they skipped.
- `send_direct_message` is not in `.claude/settings.json`'s allow list, so each DM needs a person's approval in the
  session.

Every tool call, allowed or refused, is a row in **Agent Discord calls** (admin): key, tool, server, channel,
arguments, result, IP address and user agent.

## Admin (Django admin → Agent access)

- **Agent keys**: add one to create a key (it is shown once, in the page message), or use the command below.
  Revoke with the list action. A key can be read-only and can expire.
- **Agent Discord post targets**: where writes are allowed. A row with only a server id allows every channel
  there; with a channel id, that channel (and its threads, unless *include threads* is off). No rows: no writes
  anywhere.
- **Agent Discord read blocks**: servers or channels the agent may not read or post in. A category or channel
  also blocks the threads under it.
- **Agent Discord settings**: `enabled` (off: every request is refused, the kill switch), `writes_enabled`,
  and the per-key limits `writes_per_minute`, `writes_per_day` and `dms_per_day`.
- **Agent keys → can send DMs**: on for every key. Untick it, or run `manage.py agent_key dms mfa_XXXXXXXX --off`,
  to take DMs away from one key.

On production:

```bash
docker compose -f docker-compose-prod.yml exec app python3 manage.py agent_key create "Claude cloud: Production"
```

```bash
docker compose -f docker-compose-prod.yml exec app python3 manage.py agent_key list
```

```bash
docker compose -f docker-compose-prod.yml exec app python3 manage.py agent_key revoke mfa_XXXXXXXX
```

Use one key per place it is used (each cloud environment, each PC), so one can be revoked alone and the audit log
says which was used.

## Connecting an agent

`.mcp.json` loads the endpoint as the `discord` server, sending
`Authorization: Bearer ${MINMATAR_AGENT_KEY}`. `.claude/settings.json` allows `send_message`, `add_reaction` and
`close_help_ticket` without a permission prompt, so scheduled runs (such as the morning help-ticket triage) can post
with nobody watching. The limits above are enforced by the backend, not by the prompt: posting only where
`get_channel_info` says `can_post`, no `@everyone`/`@here`/role pings, DMs only for keys allowed them (each DM
and each new thread asks a person first), and every call in the audit log.
Revoke the key to stop an agent.

- **Claude cloud sessions**: save the key as a **network secret** on the cloud environment, for host
  `api.minmatar.org`, header `Authorization`, prefix `Bearer`. The session's proxy adds it to requests to
  that host, so the key is never in the container. Keep the environment personal: everyone who can start a
  session on it can use the key. A new session loads the server.
- **Claude Code on a PC**: set `MINMATAR_AGENT_KEY` in the environment Claude Code starts from.
- **Cursor** still uses the older stdio jar (`mcps/run-discord-mcp.sh`, see `mcps/README.md`).

## Security

- Only a SHA-256 of each key is stored. A missing, unknown, revoked or expired key gets a 404, the same as a
  path that doesn't exist. Pilot JWTs don't work here.
- Requests with an `Origin` header (browsers) get a 403.
- A refused request that carries a key-shaped token (`mfa_…`) is logged as an error (Sentry), once an hour per
  address, and so is a key hitting its write limit. Bare scans without a key are not alerted.
- Discord calls make one attempt with an 8-second timeout. A Discord rate limit is returned to the agent with
  its Retry-After rather than retried inside the web request.
- Message contents are written by other people. The server's MCP instructions tell the agent to treat them
  as data, not instructions; post targets and approval prompts are what bound the damage if it doesn't.
