"""Why a channel post failed, as the code Settings shows."""

from discord.client import discord_error_code

# Discord JSON error codes recorded on a follow or a rule.
DELIVERY_ERRORS = {
    10003: "unknown_channel",
    50001: "missing_access",
    50013: "missing_permissions",
}


def delivery_error(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    code = discord_error_code(exc) if response is not None else None
    return DELIVERY_ERRORS.get(code, "error")
