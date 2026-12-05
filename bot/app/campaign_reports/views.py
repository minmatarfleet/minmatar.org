"""/campaign-timer and /campaign-structure: report to a campaign from
its coordination server or a server linked to it.

The commands are global, so they show in every server the bot is in; the
API answers "this server isn't running a campaign" elsewhere and decides
who may report (the campaign's Recon, FCs and Coordinators).
"""

from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands

from .api import ReportError, ReportRequest, list_campaigns, submit_report

logger = logging.getLogger(__name__)

STRUCTURE_TYPES = [
    ("Astrahus", "astrahus"),
    ("Fortizar", "fortizar"),
    ("Keepstar", "keepstar"),
    ("Raitaru", "raitaru"),
    ("Azbel", "azbel"),
    ("Sotiyo", "sotiyo"),
    ("Athanor", "athanor"),
    ("Tatara", "tatara"),
    ("Ansiblex Jump Gate", "ansiblex_jump_gate"),
    ("Pharolux Cyno Beacon", "pharolux_cyno_beacon"),
    ("Tenebrex Cyno Jammer", "tenebrex_cyno_jammer"),
    ("Metenox Moon Drill", "metenox_moon_drill"),
    ("Orbital Skyhook", "orbital_skyhook"),
    ("Mercenary Den", "mercenary_den"),
    ("Customs Office", "player_owned_customs_office"),
    ("Starbase (POS)", "player_owned_starbase"),
]
TIMER_STATES = [
    ("Armor", "armor"),
    ("Hull", "hull"),
    ("Anchoring", "anchoring"),
    ("Unanchoring", "unanchoring"),
]


# Discord's limits on a pop-up form.
LABEL_MAX = 45
DESCRIPTION_MAX = 100
# The reinforcement hour dropdown: "Not known", then 00:00 to 23:00 EVE.
NOT_KNOWN = "not_known"


def _select(pairs, placeholder: str, *, default: str = "", required=True):
    return discord.ui.Select(
        placeholder=placeholder,
        options=[
            discord.SelectOption(
                label=name, value=value, default=value == default
            )
            for name, value in pairs
        ],
        min_values=1,
        max_values=1,
        required=required,
    )


def _picked(select: discord.ui.Select) -> str:
    return select.values[0] if select.values else ""


def _paste_input(placeholder: str) -> discord.ui.TextInput:
    return discord.ui.TextInput(
        style=discord.TextStyle.long,
        placeholder=placeholder,
        required=True,
        max_length=1000,
    )


def _text_input(**kwargs) -> discord.ui.TextInput:
    return discord.ui.TextInput(required=False, max_length=255, **kwargs)


REINFORCE_HOURS = [("Not known", NOT_KNOWN)] + [
    (f"{hour:02d}:00 EVE", str(hour)) for hour in range(24)
]


class _ReportModal(discord.ui.Modal):
    """Shared submit: post to the API off the event loop, answer privately.

    The fields follow the website's forms (Add a timer, Report a structure):
    the same labels and hints, dropdowns where the website has them."""

    kind = ""

    def __init__(self, campaign: str, **kwargs):
        super().__init__(timeout=None, **kwargs)
        self.campaign = campaign

    def _field(self, text: str, component, description: str | None = None):
        self.add_item(
            discord.ui.Label(
                text=text[:LABEL_MAX],
                description=(
                    description[:DESCRIPTION_MAX] if description else None
                ),
                component=component,
            )
        )
        return component

    def build_request(self, interaction: discord.Interaction) -> ReportRequest:
        raise NotImplementedError

    async def on_submit(self, interaction: discord.Interaction):
        try:
            request = self.build_request(interaction)
        except ReportError as exc:
            await interaction.response.send_message(str(exc), ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            result = await asyncio.to_thread(submit_report, request)
            message = f"{result.message}\n{result.url}"
        except ReportError as exc:
            message = str(exc)
        except Exception:  # pylint: disable=broad-except
            logger.exception("Campaign %s report failed", self.kind)
            message = "Couldn't save that. Try again in a bit."
        await interaction.followup.send(message, ephemeral=True)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        logger.error("Campaign %s form failed", self.kind, exc_info=error)
        send = (
            interaction.followup.send
            if interaction.response.is_done()
            else interaction.response.send_message
        )
        await send("Couldn't save that. Try again in a bit.", ephemeral=True)


class TimerReportModal(_ReportModal):
    """The website's Add a timer: type, state, the Selected Item paste,
    then the owning corporation (the API looks up its alliance)."""

    kind = "timer"

    def __init__(self, campaign: str = ""):
        super().__init__(campaign, title="Add a timer")
        self.structure_type = self._field(
            "Type",
            _select(STRUCTURE_TYPES, "Pick a type"),
            "Show Info names it, e.g. Engineering Complex - Raitaru",
        )
        self.state = self._field(
            "State",
            _select(TIMER_STATES, "Pick a state"),
            "Reinforced is armor or hull: pick which",
        )
        self.paste = self._field(
            "Selected Item, copied",
            _paste_input(
                "Amamake - Cylinder Must Remain Unharmed\n8.6 AU\n"
                "Anchoring until 2026.11.22 00:41:49"
            ),
            "Click the structure in space and copy the Selected Item window",
        )
        self.corporation_name = self._field(
            "Owning corporation", _text_input()
        )

    def build_request(self, interaction: discord.Interaction) -> ReportRequest:
        return ReportRequest(
            guild_id=interaction.guild_id,
            discord_user_id=interaction.user.id,
            campaign=self.campaign,
            kind=self.kind,
            structure_type=_picked(self.structure_type),
            timer_state=_picked(self.state),
            selected_item_window=self.paste.value,
            corporation_name=(self.corporation_name.value or "").strip(),
        )


class StructureReportModal(_ReportModal):
    """The website's Report a structure: type and the Selected Item paste,
    then the owner, the fitting and the reinforcement hour."""

    kind = "structure"

    def __init__(self, campaign: str = ""):
        super().__init__(campaign, title="Report a structure")
        self.structure_type = self._field(
            "Type", _select(STRUCTURE_TYPES, "Pick a type")
        )
        self.paste = self._field(
            "Selected Item, copied",
            _paste_input("Kamela - Knock Knock\n3.1 AU"),
            "Click the structure in space and copy the Selected Item window",
        )
        self.corporation_name = self._field(
            "Owning corporation",
            _text_input(),
            "We fill in its alliance, and who it fights for, ourselves.",
        )
        self.fitting = self._field(
            "Fitting",
            discord.ui.TextInput(
                style=discord.TextStyle.long,
                placeholder="Paste the Scan Result list here.",
                required=False,
                max_length=4000,
            ),
            "Ship scan or Pyfa. Leave it empty if you have none",
        )
        self.reinforce_hour = self._field(
            "Reinforcement hour",
            _select(
                REINFORCE_HOURS,
                "Not known",
                default=NOT_KNOWN,
                required=False,
            ),
            "EVE time",
        )

    def build_request(self, interaction: discord.Interaction) -> ReportRequest:
        hour = _picked(self.reinforce_hour)
        return ReportRequest(
            guild_id=interaction.guild_id,
            discord_user_id=interaction.user.id,
            campaign=self.campaign,
            kind=self.kind,
            structure_type=_picked(self.structure_type),
            selected_item_window=self.paste.value,
            corporation_name=(self.corporation_name.value or "").strip(),
            fitting=(self.fitting.value or "").strip(),
            reinforce_hour=int(hour) if hour.isdigit() else None,
        )


async def campaign_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    if interaction.guild_id is None:
        return []
    try:
        campaigns = await asyncio.to_thread(
            list_campaigns, interaction.guild_id, interaction.user.id
        )
    except Exception:  # pylint: disable=broad-except
        logger.warning("Could not list campaigns for autocomplete")
        return []
    wanted = current.lower()
    return [
        app_commands.Choice(name=campaign.name[:100], value=campaign.slug)
        for campaign in campaigns
        if wanted in campaign.name.lower() or wanted in campaign.slug
    ][:25]


def register_campaign_report_commands(tree: app_commands.CommandTree):
    """Global commands: campaigns are run from other servers."""

    @tree.command(
        name="campaign-timer",
        description="Add a structure timer to this server's campaign",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        campaign="Only when this server runs more than one campaign",
    )
    @app_commands.autocomplete(campaign=campaign_autocomplete)
    async def campaign_timer(
        interaction: discord.Interaction, campaign: str = ""
    ):
        await interaction.response.send_modal(TimerReportModal(campaign))

    @tree.command(
        name="campaign-structure",
        description="Report a structure to this server's campaign",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        campaign="Only when this server runs more than one campaign",
    )
    @app_commands.autocomplete(campaign=campaign_autocomplete)
    async def campaign_structure(
        interaction: discord.Interaction, campaign: str = ""
    ):
        await interaction.response.send_modal(StructureReportModal(campaign))
