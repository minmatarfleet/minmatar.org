# What our bot may do on a Discord server

Someone adding our bot picks what it may do first, and Discord is asked for only that. The same list changes it later.
Nothing asks for Administrator. What each use offers and how its switches start is the table in
[the design](../design/discord-bot-permissions/README.md); in code it is `OFFERED` in `backend/discord/bot_permissions.py`.

## Adding and changing

- `DiscordBotAbilities.astro` is the list. Its form goes to a `/redirects/*_connect_init` page, which starts the API's
  `discord/bot/connect` with `allow=` (the picks), and for a campaign's server `server=`.
- **Adding the bot to a server it is already in sets its role to exactly what the link asks for.** So `install_bits` adds
  what the server's other uses need (`guild_uses`): a corporation and a campaign can share a server, and alliance alerts or
  our assistant may post there (`FIXED`). **A new thing that posts on servers needs a use there**, or a link can take its
  permissions away.
- The server is only known once Discord sends the person back. When it needs more than the link asked for, the callback
  doesn't finish the install but sends them round once more (`bot_install.ask_for_more`).
- What another use is set up for shows as "In use elsewhere", without a switch. Where both could pick something and the other
  isn't set up for it, this list decides, or neither could turn it off.
- A change names its server (`guild_id`, `disable_guild_select`), and the callback refuses any other.
- A manager changing an ally's server doesn't take over its link: it still stops with the coordinator who made it.
- **Our main server is refused** before the install finishes: adding the bot there again would reset its role.
- A link without `allow` ("Add the bot again") keeps what the list shows.

## Knowing what it can do

`DiscordGuild.bot_permissions` holds what the bot's own roles allow, not what @everyone may do. It is read from Discord when
a page shows the list (the answer is kept 20 seconds per server), after an install, and by the guild sync. When Discord doesn't
answer the page shows the stored copy and says so. `lacks()` is false while nothing was read, so an unread server behaves as
before; an install that can't be read back is stored as unread.

The site follows it: no invite, nickname or kick is tried where that is off (`discord_bot.py`, `guild_roles.py`,
`external_guild.py`, `role_invites.py`). Turning the invite off leaves a corporation's fleet posts on.

## Administrator

Administrator sees every private channel. Before it goes, the list names the channels the site posts in that the bot would
lose (`lost_channels`, from `permissions.channel_permissions`).

Admin > Site > Discord servers (superusers) lists the servers where the bot can do more than it needs
(`server_review.py`). Each opens its steps, and "Check now" reads Discord again. For the main server the steps are done by
hand in Discord; what its role needs is `MAIN_GROUPS`. **Add to `MAIN_GROUPS` when the site or a tool starts doing something
new there**, or it will work only while the bot is an administrator.
