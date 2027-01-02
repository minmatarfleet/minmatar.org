from app.links import (
    fleet_share_url,
    fleet_url,
    new_player_fleet_guide_url,
)

# The bot answers this button (bot/app/fleet_coming/views.py): its prefix
# must match bot/app/custom_ids.py, which discord/test_bot_custom_ids.py
# checks.
FLEET_COMING_CUSTOM_ID_PREFIX = "fleet_coming:"
COMING = "I'm coming"
RECORDING_NOTICE = "Fleet comms may be recorded and posted publicly."


def fleet_coming_custom_id(fleet_id: int) -> str:
    return f"{FLEET_COMING_CUSTOM_ID_PREFIX}{int(fleet_id)}"


def _coming_button(fleet_id: int) -> dict:
    """Signs the pilot who presses it up for the fleet, in one press."""
    return {
        "style": 3,
        "label": COMING,
        "custom_id": fleet_coming_custom_id(fleet_id),
        "disabled": False,
        "type": 2,
    }


def without_coming_button(payload: dict) -> dict:
    """The ping for a place where I'm coming doesn't belong: a private
    fleet's thread (its pilots answer their invite) and a campaign
    coordinator's server (its pilots have no account with us)."""
    rows = [
        {
            **row,
            "components": [
                button
                for button in row["components"]
                if not button.get("custom_id", "").startswith(
                    FLEET_COMING_CUSTOM_ID_PREFIX
                )
            ],
        }
        for row in payload.get("components", [])
    ]
    return {**payload, "components": rows}


def get_fleet_discord_notification(
    fleet_id,
    fleet_type,
    fleet_location,
    fleet_audience,
    fleet_commander_name,
    fleet_commander_id,
    fleet_description,
    fleet_voice_channel,
    fleet_voice_channel_link,
    fleet_doctrine=None,
    fleet_start_time=None,
    is_pre_ping=False,
    content="@everyone",
    fleet_commander_in_game_name=None,
    fleet_objective=None,
    fleet_variant=None,
):
    description = ""
    description += f"**TYPE**: {fleet_type.upper()}\n"
    if fleet_commander_in_game_name:
        # The FC is on another character: the name to x up to in game.
        description += (
            f"**FC IN GAME**: {fleet_commander_in_game_name.upper()}\n"
        )
    if is_pre_ping:
        # pylint: disable=inconsistent-quotes
        description += f"**START TIME**: {fleet_start_time.strftime('%Y-%m-%d %H:%M')} EVE | <t:{int(fleet_start_time.timestamp())}> LOCAL\n"
    else:
        if fleet_voice_channel:
            # A channel mention or a markdown link: never upper-cased.
            description += f"**VOICE CHANNEL**: {fleet_voice_channel}\n"
    description += f"**LOCATION**: {fleet_location.upper()}\n"
    if fleet_doctrine and fleet_variant:
        # Which ships to bring, before the pilot opens the fleet.
        description += f"**DOCTRINE**: {fleet_doctrine.name.upper()}\n"
        description += f"**VARIANT**: {fleet_variant.said.upper()}\n"
    description += f"**AUDIENCE**: {fleet_audience.upper()}\n"
    objective = (fleet_objective or "").strip()
    if objective:
        description += f"\n**OBJECTIVE**: {objective}\n"
    if fleet_description:
        description += f"\n**BRIEFING**: {fleet_description}\n"

    description += (
        "\n**CAPTURE**: Video with fleet voice, combat log, screenshots\n"
        f"{RECORDING_NOTICE}\n"
    )

    if is_pre_ping:
        title = "FLEET PRE-PING"
    else:
        title = "INCOMING PING TRANSMISSION..."

    payload = {
        "content": content,
        # The content is built by the code (@everyone, @here or the group's
        # role); the FC's text sits in the embed, which never pings.
        "allowed_mentions": {"parse": ["everyone", "roles", "users"]},
        "components": [
            {
                "type": 1,
                "components": [
                    _coming_button(fleet_id),
                    {
                        "style": 5,
                        "label": "Join Voice Channel",
                        "url": (
                            fleet_voice_channel_link
                            if fleet_voice_channel_link
                            else "https://discord.gg/minmatar"
                        ),
                        "disabled": is_pre_ping
                        or not fleet_voice_channel_link,
                        "type": 2,
                    },
                    {
                        "style": 5,
                        "label": "View Fleet Information",
                        "url": fleet_url(fleet_id, ended=True),
                        "disabled": False,
                        "type": 2,
                    },
                    {
                        "style": 5,
                        "label": "New Player Instructions",
                        "url": new_player_fleet_guide_url(),
                        "disabled": False,
                        "type": 2,
                    },
                ],
            }
        ],
        "embeds": [
            {
                "type": "rich",
                "title": title,
                "description": description,
                "color": 0xB7321E,
                "author": {
                    "name": f"{fleet_commander_name}",
                    "icon_url": f"https://images.evetech.net/characters/{fleet_commander_id}/portrait?size=32",
                },
                "url": fleet_url(fleet_id, ended=True),
                "footer": {
                    "text": "Minmatar Fleet FC Team",
                    "icon_url": "https://minmatar.org/wp-content/uploads/2023/04/Logo13.png",
                },
            }
        ],
    }
    return payload


def get_share_fight_notification(
    fleet_id: int,
    title: str,
    fleet_commander_name: str,
    fleet_commander_id: int,
) -> dict:
    """Asks the pilots of a finished fleet for what they captured. Each
    button opens its form on the fleet page; nobody is mentioned."""
    return {
        "content": "",
        "allowed_mentions": {"parse": []},
        "embeds": [
            {
                "type": "rich",
                "title": title,
                "url": fleet_url(fleet_id, ended=True),
                "description": "Fleet over. Share the fight.",
                "color": 0xB7321E,
                "author": {
                    "name": fleet_commander_name,
                    "icon_url": f"https://images.evetech.net/characters/{fleet_commander_id}/portrait?size=32",
                },
            }
        ],
        "components": [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5,
                        "label": label,
                        "url": fleet_share_url(fleet_id, form),
                    }
                    for label, form in (
                        ("Video", "video"),
                        ("Combat log", "log"),
                        ("Screenshots", "screenshots"),
                    )
                ],
            }
        ],
    }


def scout_result(
    *,
    watched: int | None,
    system: str,
    pilots: int,
    resolved: bool,
    hostile: int,
    here: bool,
    capitals: int | None = None,
) -> str:
    """What a scout's report found, in a few words. ``watched`` is how many
    of the alliance the FC asked for, None for a location; ``here`` whether
    ``system`` is that location. ``capitals`` is how many capital pilots
    were found, where those were asked for."""
    if capitals is not None:
        pilots_word = "pilot" if capitals == 1 else "pilots"
        found = f"{capitals} capital {pilots_word}" if capitals else "none"
        return f"{found} in {system}"
    if watched is not None:
        return f"{watched} in {system}" if watched else "no sign of them"
    if not pilots:
        return "nobody there"
    if not resolved:
        where = "Local" if here else f"{system}'s Local"
        return f"{pilots} in {where}, sides unknown"
    return f"{hostile} hostile"
