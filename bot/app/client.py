import asyncio

import discord
import requests
from discord import app_commands
from discord.ext import tasks

from app.settings import settings

from .apply_reply import answer_apply, may_read_messages
from .associates.views import register_associate_buttons
from .lp_purchases.views import register_lp_purchase_buttons
from .timer_form import TimerForm
from .tickets.sync import deploy_or_update_panel
from .tickets.views import register_close_ticket_buttons
from .notifications.views import register_notification_buttons
from .buyback.views import register_buyback_buttons
from .lp_buyback.views import register_lp_buyback_buttons
from .npsi.views import register_npsi_buttons
from .tribe_chiefs.views import register_tribe_chief_buttons
from .tribe_invites.views import register_tribe_invite_buttons
from .fleet_coming.views import register_fleet_coming_button
from .fleet_scouting.views import register_fleet_scouting_buttons
from .fleet_invites.views import register_fleet_invite_buttons
from .fleet_invites.feedback import register_fleet_invite_feedback
from .fleet_invites.feedback_form import register_fleet_invite_feedback_form
from .mentors.views import register_mentor_buttons
from .campaign_reports.views import register_campaign_report_commands
from .voicetracking_api import (
    ACTIVITY_RECORDS_URL,
    GUILDS_SYNC_URL,
    TRACKED_VOICE_CHANNELS_URL,
    CreateActivityRecordRequest,
    SyncGuildsRequest,
    SyncGuildItem,
    TrackedVoiceChannelsResponse,
)

GUILD_ID = settings.DISCORD_GUILD_ID
GUILD_IDS = [GUILD_ID]
GUILDS = [discord.Object(id=guild_id) for guild_id in GUILD_IDS]


class MyClient(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.voice_states = True
        intents.members = True
        # The bot also sits in tribe and corporation servers, where it only
        # makes invites or manages one role. Only the alliance server needs
        # its whole member list in memory (chunked in on_ready).
        super().__init__(intents=intents, chunk_guilds_at_startup=False)

        self.tree = app_commands.CommandTree(self)

    async def on_ready(self):
        print(f"Logged in as {self.user} (ID: {self.user.id})")
        print("------")
        guild = self.get_guild(int(GUILD_ID))
        if guild and not guild.chunked:
            await guild.chunk()
        await sync_guilds_to_api()
        await deploy_or_update_panel(self)
        track_voice_channels.start()
        sync_help_ticket_panel.start()

    async def on_guild_join(self, guild: discord.Guild):
        # A corporation added the bot: the API learns the server right away.
        print(f"Joined guild {guild.name} ({guild.id})")
        await sync_guilds_to_api()

    async def on_guild_remove(self, guild: discord.Guild):
        # Kicked or the server was deleted: corporation pages stop linking
        # to the bot's invite on the next refresh.
        print(f"Left guild {guild.name} ({guild.id})")
        await sync_guilds_to_api()

    async def on_message(self, message: discord.Message):
        await answer_apply(message)

    async def setup_hook(self) -> None:
        # Runs after login (which reads the application) and before the
        # gateway connects with these intents.
        if may_read_messages(self.application):
            # pylint: disable-next=protected-access
            self._connection._intents.message_content = True
        else:
            print(
                "Message Content is off for this bot: it won't answer apply. "
                "Turn it on in the Developer Portal and restart the bot."
            )
        register_close_ticket_buttons(self)
        register_associate_buttons(self)
        register_lp_purchase_buttons(self)
        register_notification_buttons(self)
        register_lp_buyback_buttons(self)
        register_buyback_buttons(self)
        register_npsi_buttons(self)
        register_tribe_invite_buttons(self)
        register_tribe_chief_buttons(self)
        register_fleet_coming_button(self)
        register_fleet_scouting_buttons(self)
        register_fleet_invite_buttons(self)
        register_fleet_invite_feedback_form(self)
        register_mentor_buttons(self)
        register_fleet_invite_feedback(self.tree, GUILDS)
        register_campaign_report_commands(self.tree)
        for guild in GUILDS:
            print(f"Syncing commands for {guild.id}")
            await self.tree.sync(guild=guild)
        # Global commands reach campaign coordination and linked servers.
        print("Syncing global commands")
        await self.tree.sync()


client = MyClient()


RAT_QUOTE_URL = f"{settings.API_URL}/reminders/rat-quote"


@client.tree.command(guilds=GUILDS, description="Submit a timer")
async def timer(interaction: discord.Interaction):
    await interaction.response.send_modal(TimerForm())


@client.tree.command(guilds=GUILDS, description="Fetch a random Rat Bible quote")
async def bible(interaction: discord.Interaction):
    await interaction.response.defer()
    try:
        response = await asyncio.to_thread(
            requests.get,
            RAT_QUOTE_URL,
            headers={"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"},
            timeout=5,
        )
        response.raise_for_status()
        data = response.json()
        quote = data.get("quote", "")
        if not quote:
            await interaction.followup.send("No quote received from the Rat Bible.")
            return
        await interaction.followup.send(quote)
    except requests.RequestException as e:
        await interaction.followup.send(f"Could not fetch a Rat Bible quote: {e!s}")


def _fetch_tracked_voice_channels():
    response = requests.get(
        TRACKED_VOICE_CHANNELS_URL,
        headers={"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"},
        timeout=5,
    )
    response.raise_for_status()
    return TrackedVoiceChannelsResponse.model_validate(response.json()).channels


async def sync_guilds_to_api():
    guilds = [
        SyncGuildItem(id=guild.id, name=guild.name) for guild in client.guilds
    ]
    if not guilds:
        print("No guilds connected; skipping guild sync.")
        return

    try:
        response = await asyncio.to_thread(
            requests.post,
            GUILDS_SYNC_URL,
            json=SyncGuildsRequest(guilds=guilds).model_dump(),
            headers={"Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"},
            timeout=5,
        )
        response.raise_for_status()
        print("Synced guilds to API:", response.json())
    except requests.RequestException as error:
        print("Failed to sync guilds to API: %s" % error)


@tasks.loop(seconds=60)
async def track_voice_channels():
    """Poll configured voice channels and submit minute records to the API."""
    guild = client.get_guild(int(GUILD_ID))
    if not guild:
        print(f"Guild with ID {GUILD_ID} not found.")
        return

    try:
        tracked_channels = await asyncio.to_thread(_fetch_tracked_voice_channels)
    except requests.RequestException as error:
        print("Failed to fetch tracked voice channels: %s" % error)
        return

    if not tracked_channels:
        return

    for tracked_channel in tracked_channels:
        voice_channel = guild.get_channel(tracked_channel.channel_id)
        if not voice_channel:
            print(
                "Tracked channel %s (%s) not found in guild."
                % (tracked_channel.name, tracked_channel.channel_id)
            )
            continue
        if not isinstance(
            voice_channel, (discord.VoiceChannel, discord.StageChannel)
        ):
            print(
                "Tracked channel %s (%s) is not a voice channel."
                % (tracked_channel.name, tracked_channel.channel_id)
            )
            continue
        if not voice_channel.members:
            continue

        usernames = [member.name for member in voice_channel.members]
        print(
            "Submitting voice tracking for %s users in %s"
            % (len(usernames), voice_channel.name)
        )
        try:
            response = await asyncio.to_thread(
                requests.post,
                ACTIVITY_RECORDS_URL,
                json=CreateActivityRecordRequest(
                    activity_type="voice_minute",
                    quantity=1,
                    channel_id=voice_channel.id,
                    channel_name=voice_channel.name,
                    usernames=usernames,
                ).model_dump(),
                headers={
                    "Authorization": f"Bearer {settings.MINMATAR_API_TOKEN}"
                },
                timeout=5,
            )
            response.raise_for_status()
            print(response.json())
        except requests.RequestException as error:
            print(
                "Failed to submit voice tracking for %s: %s"
                % (voice_channel.name, error)
            )


@track_voice_channels.before_loop
async def before_track_voice_channels():
    await client.wait_until_ready()


@tasks.loop(minutes=1)
async def sync_help_ticket_panel():
    await deploy_or_update_panel(client)


@sync_help_ticket_panel.before_loop
async def before_sync_help_ticket_panel():
    await client.wait_until_ready()
