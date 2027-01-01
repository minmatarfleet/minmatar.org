# Discord bot permissions: what changes, and what it builds on

Status: built ([#4210](https://github.com/minmatarfleet/minmatar.org/issues/4210)). How it works: [discord-bot-permissions.md](../../auth/discord-bot-permissions.md). The screens are the images in this folder.
The corporations, servers, campaign, channels and pilots are made up, so don't use them to check a build.

Someone who runs a Discord server opens this to add our bot, and wants to give it only what they will use.

## What is wrong today

- Campaign links ask for Administrator, on our servers and on allies' servers.
- Corporations are asked for eight permissions at once, Kick Members included. The text beside the button says that the bot can't send messages.
- A tribe's own server is asked for Kick Members and Create Invite, which nothing there uses.
- A tribe group's second server says "Add the bot to the server first" and has no button for it.
- Nobody can see what the bot is allowed to do on a server, or change it, from the site.

## What each use asks for

"On" and "off" are how the switch starts. "Always" has no switch.

| What it does | Discord's name | Corporation | Ally in a campaign | Our campaign server | Tribe | Group's second server |
| --- | --- | --- | --- | --- | --- | --- |
| See channels | View Channels | Always | Always | Always | Always | Always |
| Keep or send invites | Create Invite | On | | On | | On |
| Post | Send Messages, Embed Links | Off | Always | Always | | |
| Ping | Mention @everyone, @here and All Roles | Off | On | On | | |
| Give roles | Manage Roles | Off | | On | On | On |
| Name members | Manage Nicknames | Off | | | Off | Off |
| Remove people | Kick Members | Off | | | | Off |
| Let assistants read | Read Message History | | | Off | | |

An empty cell isn't offered there. Nothing asks for Administrator. Turning on pings for a corporation turns on posts, and turning
off posts turns off pings.

## How it behaves

- The choices come before Discord's page. Each line says what the bot does, with Discord's own name under it, so the two pages match.
- After connecting, the same list is called "What the bot can do". Changing it opens the save bar: "Discord asks you to confirm", with
  Discard and Continue to Discord. The bot can't change its own role, so every change goes through Discord.
- Cancelled in Discord: "You cancelled in Discord, so nothing changed."
- A setting that needs a permission the bot lacks says so in place, with Allow in Discord.
- Where the bot is still an administrator, the row says so and offers Reduce permissions, which lists all it needs.
- Save changes on the corporation's access settings shows only after a change, so there is one red button.

| Where | Shape |
| --- | --- |
| Corporation settings, a group's second server | The list on the page |
| Campaign, a tribe's page | A dialog, a bottom drawer on phones |
| Admin, Site, Discord servers | A list of servers: those where the bot can do more than it needs, then the rest |

## Taking Administrator off a server

The order matters, because without Administrator the bot no longer sees private channels:

1. Add the bot to each private channel it posts in.
2. Turn on what its role needs.
3. Turn Administrator off, then check that everything still works.

`channel_permissions()` in `backend/discord/permissions.py` can work out which channels would be lost.

## What it builds on, and what it lacks

- `SettingsGroup`, `SettingRow`, `Switch`, `SaveBar`, `DialogButton` and `DialogActions` make the list and the dialogs. Phones follow
  [phone-drawers](../phone-drawers/README.md).
- **Adding the bot again sets its role to what the link asks for.** So each link must ask for everything that server already uses, plus the
  new thing. A server can serve both a corporation and a campaign, and the campaign link has no check for that today. Test this on a real
  server first, because the whole design rests on it.
- **The stored permissions can be out of date.** Read them from Discord when the page opens, before saying what the bot can do.
- **Discord asks for two-factor sign-in** for some of these, such as Kick Members, on servers that require it.
- **The bot only acts on people below its own role.** The role's place in the list is set in Discord.
- The list is a feature block (`DiscordBotAbilities.astro`), not part of the shared library.
