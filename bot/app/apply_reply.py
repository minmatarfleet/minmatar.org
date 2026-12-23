"""Answers "apply" in #public with a card that opens the corporation quiz."""

from __future__ import annotations

import time

import discord

from app.settings import settings

TRIGGER = "apply"
# Several people often type it together: one card is enough for all of them.
WAIT_SECONDS = 30
# The recruitment link that counts who came from this card (/go/<code>/...),
# made by the backend's recruitment migration 0003.
LINK_CODE = "apply"
ACCENT = discord.Colour(0xB8351F)

_last_answer: dict[int, float] = {}


def _url(path: str) -> str:
    return f"{settings.WEB_URL.rstrip('/')}{path}"


def build_card() -> tuple[discord.Embed, discord.ui.View]:
    embed = discord.Embed(
        title="Find your corporation",
        description=(
            "Answer four questions and we'll match you with a corporation. "
            "Apply on the website and a recruiter will reply here in Discord."
        ),
        colour=ACCENT,
    )
    embed.set_image(url=_url("/images/corporations/quiz/discord.jpg"))
    view = discord.ui.View()
    for label, target in (
        ("Take the quiz", "quiz"),
        ("See all corporations", "corporations"),
    ):
        view.add_item(
            discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.link,
                url=_url(f"/go/{LINK_CODE}/{target}"),
            )
        )
    return embed, view


def is_trigger(message: discord.Message) -> bool:
    return (
        message.channel.id == settings.DISCORD_PUBLIC_CHANNEL_ID
        and not message.author.bot
        and message.webhook_id is None
        and message.content.strip().lower() == TRIGGER
    )


async def _answered_message(message: discord.Message) -> discord.Message:
    """The message "apply" replied to, so the newcomer it was typed for gets
    the card; the "apply" message itself when there is none to answer."""
    reference = message.reference
    if reference is None or reference.message_id is None:
        return message
    replied_to = reference.resolved
    if replied_to is None:
        try:
            replied_to = await message.channel.fetch_message(
                reference.message_id
            )
        except discord.HTTPException:
            return message
    if not isinstance(replied_to, discord.Message) or replied_to.author.bot:
        return message
    return replied_to


async def answer_apply(message: discord.Message) -> bool:
    """Post the card when the message asks for it. True when it did."""
    if not is_trigger(message):
        return False
    now = time.monotonic()
    last = _last_answer.get(message.channel.id)
    if last is not None and now - last < WAIT_SECONDS:
        return False
    # Claimed before the first await, so two messages can't both pass.
    _last_answer[message.channel.id] = now
    target = await _answered_message(message)
    embed, view = build_card()
    try:
        await target.reply(embed=embed, view=view)
    except discord.HTTPException as error:
        _last_answer.pop(message.channel.id, None)
        print(f"Could not answer apply: {error}")
        return False
    return True


def may_read_messages(application: discord.AppInfo | None) -> bool:
    """Whether Message Content is on for the bot in the Developer Portal.
    Asking Discord for it while it is off stops the bot from starting."""
    if application is None:
        return False
    flags = application.flags
    return bool(
        flags.gateway_message_content or flags.gateway_message_content_limited
    )
