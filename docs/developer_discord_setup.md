# Discord Setup For Local Development with Discord Integration

This guide walks you through setting up Discord integration for the minmatar.org platform, including creating a Discord server, application, and bot for the purposes of local development

## Overview

The minmatar.org platform integrates with Discord for:
- **User Authentication**: Single sign-on using Discord OAuth2
- **Role Management**: Automatic role synchronization between the application and Discord server
- **Notifications**: Fleet pings, structure alerts, and administrative messages
- **Bot Commands**: Timer submissions
- **User Management**: Nickname synchronization and automatic role assignment

## Step 1: Create Discord Accounts

**Note**: It is recommended to use at least two discord accounts, one to setup the server/discord app/discord bot, and one to act as a user.
If needed you can go further and have a third so that you can have one user be a 'director' and one be a 'regular joe' for testing such things as team applications or corp applications as well as permissions.

To use multiple discord accounts at the same time on the same device you can utilize private/incognito browsing,  or you can use different browsers (like firefox + chrome + edge).

you can use your existing main discord account as one of these. It is recomended to use your main discord account as the admin, so the others are disposable and you won't lose the server/app/bot setup.

## Step 2: Create Discord Application

Do this while logged in as the discord user you wish to act as 'admin' (likely your main)

1. **Go to Discord Developer Portal**:
   - Visit: https://discord.com/developers/applications
   - Click "New Application"
   - Give it a name (e.g., "Minmatar Fleet App - Dev")

2. **Configure OAuth2 Settings**:
   - Go to "OAuth2"
   - Add Redirect URLs:
     - `http://localhost:8000/api/users/callback` (for development)
     - `http://localhost:8000/oauth2/login/redirect` (for admin login)
     - `http://localhost:8000/api/eveonline/corporations/corporations/discord/bot/callback` (corporations adding the bot, `DISCORD_CORP_BOT_REDIRECT_URL`)
     - `http://localhost:8000/api/tribes/discord/bot/callback` (tribe chiefs adding the bot, `DISCORD_TRIBE_BOT_REDIRECT_URL`)
     - `http://localhost:8000/api/campaigns/discord/bot/callback` (campaign managers and coordinators adding the bot, `DISCORD_CAMPAIGN_BOT_REDIRECT_URL`)

3. **Get Application Credentials**:
   - From "OAuth2":
     - Copy **Client ID** → `DISCORD_CLIENT_ID`
     - Click Reset Secret. Then Copy **Client Secret** → `DISCORD_CLIENT_SECRET`
     - ⚠️ **Keep this token secret!**


## Step 2: Create Discord Server

Do this while logged in as the discord user you wish to act as 'admin' (likely your main)

1. **Use the provided template** to create your Discord server:
   - Click this link: https://discord.new/eJBCDrW8kWgA (or check with technology team if it has gone stale)
   - This creates a server with the appropriate channel and role structure for minmatar.org

2. **Get your Server ID** (Guild ID):
   - Right-click on your server name → "Copy Server ID"
   - Save this ID - you'll need it for `DISCORD_GUILD_ID`

## Step 3: Create Discord Bot

1. **Enable Bot in your Application**:
   - Go to "Bot" section in your Discord application
   - Click "Add Bot" if not already created
   - Configure bot settings:
     - Set a username (e.g., "Minmatar Fleet")
     - Upload an avatar if desired

2. **Configure Bot Settings**:
   - In the "Bot" section, enable these.
     - **Authorization Flow**:
       - Public Bot: True
       - Requires OAuth2 Code Grant: False
     - **Privileged Gateway Intents**:       
       - Presence Intent: False
       - Server Members Intent: True (required: without it Discord refuses
         to list a server's members with `403 Missing Access`, so role sync,
         the member policy, role stripping and Invite missing members
         can't run, and Settings wrongly
         says the bot needs Manage Roles)
       - Message Content Intent: True
   
3. **Get Bot Token**:
   - In "Bot" section, click "Reset Token"
   - Copy the token → `DISCORD_BOT_TOKEN`
   - ⚠️ **Keep this token secret!**

## Step 4: Invite Bot to Server

1. **Generate Invite Link**:
   - Go to "OAuth2" → "URL Generator"
   - Select scopes:
     - ✅ `bot`
     - ✅ `applications.commands`
   - Select bot permissions
     - ✅ `View Channels`
     - ✅ `Send Messages`
     - ✅ `Manage Roles`
     - ✅ `Manage Nicknames`
     - ✅ `Create Public Threads`
     - ✅ `Create Private Threads`
     - ✅ `Manage Threads`
     - ✅ `Send Messages in Threads`
     - ✅ `Use Slash Commands`
     - The permission bitmask is 311787785216 FYI
   - Copy the URL

2. **Invite Bot**:
   - Open the generated URL in your browser while logged in as the dev server admin
   - Select your server
   - Authorize the bot

## Step 5: Configure Bot Role Hierarchy

1. **Set Bot Role Position**:
   - Go to your Discord server
   - Right-click the server name → "Server Settings"
   - Go to "Roles" in the left sidebar
   - Find the role matching your bot's name (auto-created when bot joined)
   - Drag this role to the **top** of the role list
   - ⚠️ **Important**: The bot can only manage roles positioned **below** its own role in the hierarchy

## Corporation and tribe Discord servers

A corporation's CEO or a director adds the bot from the corporation Settings
tab. A tribe chief does the same from the tribe page. They pick what the bot
may do before Discord's page opens, and can change it later
(`docs/auth/discord-bot-permissions.md`). The bot can keep one
7-day invite fresh for a corporation page, and on either kind of server it
adds or removes existing roles that a director or chief mapped
(`discord/guild_roles.py`). The same pass sets each linked member's nickname
to `[TICKER] Main`, as on the alliance Discord. Discord refuses that for the
server owner and anyone whose top role is at or above the bot's; after three
refusals in a row the pass stops renaming and logs a warning. Where naming
members is turned off, it doesn't try. It never creates roles.
A bare invite link still asks only for Create Instant Invite and View
Channel, so it cannot reset a managed role to Manage Roles.

Mapped states for a corporation are member, director, recruiter, structure
manager, and alliance member. A tribe maps member and alliance member.
Structure manager is the pilot-facing name for the `stewards` list. The
alliance auth group stays `Corp <TICKER> Gunner`. These mappings are not an
`auth.Group` source, and the role pass never kicks anyone.

A corporation's Discord can take in other corporations from the alliance or
the Associates (`discord/guild_corporations.py`, `DiscordGuildCorporation`;
screens in `docs/design/shared-corporation-discord/`). Each is a row in
Roles with the one role its members get; its directors and recruiters get
none of their own. The added corporation's CEO gets a Discord message (its directors, when
the CEO isn't on the site), and a
leader of it accepts or declines in its own Settings. Someone who leads both
adds it in one step. Until it is accepted nothing counts. After that its
members get the role, and count as corporation members for the member policy
and for "Remove all roles from pilots who leave" below. Its own Discord
settings don't change. A corporation that leaves the alliance or the
Associates stops counting, and its members lose the role. Once it accepted,
only the server's leaders can take it off. Taking a row off stops the bot from setting that role:
pilots who have it keep it, as with any other row, unless the policy or the
role removal takes it. A server takes up to 20 added corporations.

A corporation install also asks for Kick Members, for the optional member
policy (`discord/guild_access.py`): "Corporation members only" or "Alliance
members only". An hourly pass (`discord.tasks.enforce_guild_member_policy`)
puts anyone who doesn't qualify on a pending list and removes them once
they've been on it for the chosen grace period (1 hour to 7 days). They drop
off the list as soon as they qualify. It never removes bots, the server
owner, exempted usernames, or staff (Administrator, Manage Server, Kick or
Ban Members, or a role at or above the bot's). A pass that would remove more
than a quarter of the server (and more than 10 people) removes nobody until a
director approves it in Settings. Servers added before this need the bot
added again to pick up Kick Members.

A corporation can also turn on "Remove all roles from pilots who leave"
(`discord/guild_departures.py`, off by default). Every 15 minutes
(`discord.tasks.strip_departed_guild_roles`) the bot flags linked pilots who
were in the corporation (a character's stored ESI corporation history) and
are no longer in it or in an alliance member corporation. Applicants and
guests who were never members are left alone. After the member policy's
grace period (`member_grace_hours`) a flagged pilot loses every role the bot
can remove, not only the mapped roles, in one `PATCH` per person, and a
`DiscordRoleStrip` row records which roles were removed (kept 90 days, listed
in Settings). They stay on the server; kicking is still the member policy's
job. Unlinked accounts, bots, the server owner, exempted usernames and staff
are left alone, and @everyone, managed roles and roles at or above the bot's
are never removed. The same brake applies: a pass that would strip more than
a quarter of the server (and more than 10 people) waits for a director. The
approval covers only people flagged before it, no more than the held count,
for six hours, and a pass that stops early keeps it. If the bot loses Manage
Roles, the pass stops and Settings asks for the bot to be added again.

- Set `DISCORD_CORP_BOT_REDIRECT_URL`, `DISCORD_TRIBE_BOT_REDIRECT_URL` and
  `DISCORD_CAMPAIGN_BOT_REDIRECT_URL` to the callbacks above (and list them
  under OAuth2 > Redirects). Without the corporation URL the Settings tab
  offers only a pasted link. Without the tribe URL the tribe page does not
  offer the bot. Without the campaign URL a campaign's Coordination Discord
  cannot add the bot (a plain `scope=bot` link is refused once Code Grant is
  on).
- The bot must stay a **Public Bot**, or nobody but the application owner can
  add it.
- In production, turn on **Requires OAuth2 Code Grant**. The bot then joins a
  server only after the backend exchanges the code. The callback refuses a
  missing guild id, the alliance Discord, a Fishermen server, and a server
  another corporation or tribe already uses *before* that exchange. Re-adding
  the bot resets its managed role to the install permissions, so give the bot
  its real permissions on the alliance Discord through a separate role, not
  the managed one. The same-org re-add is allowed: that is how a server picks
  up Manage Roles.
- A server used only by a corporation or a tribe stays out of the admin
  channel pickers (`discord.channels.admin_picker_guilds`). Fishermen stays
  in that list and keeps its own seat sync.

## Step 6: Configure Environment Variables

Set these variables to your `.env` file:

```bash
# Discord Integration
DISCORD_BOT_TOKEN=your_bot_token_here
DISCORD_CLIENT_ID=your_client_id_here
DISCORD_CLIENT_SECRET=your_client_secret_here
...

# Server and Channel Configuration
DISCORD_GUILD_ID=your_server_id_here
DISCORD_PEOPLE_TEAM_CHANNEL_ID=your_people_channel_id_here
DISCORD_TECHNOLOGY_TEAM_CHANNEL_ID=your_tech_channel_id_here
... others
```

## Step 7: Some Manual Steps For Permissions

These could be automated at some point

### Schedule Channel
1. Go to the `Schedule` Channel in your discord server. 
1. In the main chat pane click `Add members or roles`
1. Select the role matching the name of your bot to add it to the channel
1. In the channel select click `edit settings` on the `Schedule` channel
1. Under Permissions -> Advanced Permissions click your bot role name
1. Tick the `View Channel` permission
1. Tick the `Send Messages` permission

### Other Private Channels

For any other private channels that the bot may interact with follow these steps.
(e.g. people team, tech team and alliance-pings all receive messages from the bot)

1. In the main chat pane click `Add members or roles`
1. Select the role matching the name of your bot to add it to the channel

## Step 8: Bot App Setup (local Bot Application)

this application constantly listens to the discord server for live interaction.
Its commands include /timer to post a timer (sent as the member who ran it:
the API checks that member's timer rights, and a Discord account that isn't
linked to a site account is told to link it first), and /campaign-timer and
/campaign-structure to report to a campaign from its Discord servers, with
pop-up forms that match the website's Add a timer and Report a structure. The
campaign commands are global: Discord can take up to an hour to show them
after the first sync.


1. **Configure Bot Environment**:
   - Create .env from .env.example in the bot folder (`bot/.env`):
   ```bash
   DISCORD_BOT_TOKEN=your_bot_token_here
   MINMATAR_API_TOKEN=your_api_token_here
   DISCORD_GUILD_ID=your_guild_id
   DISCORD_HELP_CHANNEL_ID=your_help_channel_id
   DISCORD_MODERATOR_ROLE_ID=your_moderator_role_id
   ... plus any channel ids needed
   ```

## Step 9: Verify the setup

```bash
# Check Discord API connectivity
cd backend
source .env
python manage.py shell_plus
from discord.client import DiscordClient
discord = DiscordClient()
discord.get_roles()  # Should return server roles
```

## Step 10: send a test message, and set up the schedule channel

Right click the schedule channel and copy its channel ID for this script:
```bash
cd backend
source .env
python manage.py shell_plus
from discord.client import DiscordClient
discord = DiscordClient()
discord.create_message(123456789, 'primer message')  # use the channel id instead of 123456789
```
To have the bot keep the fleet schedule there, register the channel under Discord channels in Django admin, then add a forwarding rule for it: event Fleet schedule, owner Alliance ([channel-forwarding.md](notifications/channel-forwarding.md)).

## Security Considerations

- **Never commit tokens or secrets** to version control
- Use environment variables for all secrets
- **Pilot-written text can't ping everyone.** `DiscordClient.create_message(channel, "text")`, `update_message(..., message="text")`, `create_forum_thread` and `ForumThreadMirror.post` send `allowed_mentions` `{"parse": ["users"]}` (`TEXT_ALLOWED_MENTIONS`), so an `@everyone`, `@here` or role mention in the text doesn't notify. A `payload=` message without `allowed_mentions` gets the same default (`with_default_mentions`), so a message that pings everyone or a role on purpose sets `allowed_mentions` itself: `{"parse": ["everyone"]}` as `private_fleet_discord` and `tribes.helpers.fleet_post_destinations` do, `mention_only_roles(role_id)` for one role (group post and event announcements, the Express LP starter, recruiter alerts), or an explicit list as the application thread does (`applications.discord.application_starter_mentions`). The fleet ping builder (`fleets.notifications`) allows everyone, roles and users: its content is built by the code and the FC's text sits in an embed.

For Discord API documentation: https://discord.com/developers/docs
