"""Shared by the standings endpoints."""

from __future__ import annotations

from intel.endpoints.affiliations.common import endpoint

NO_GROUP = "EVE has no group like that."
NO_RECORD = "That isn't saved here any more."
NOT_RECOMMENDED = "Someone already decided on that. Refresh the page."
ESI_DOWN = "EVE didn't answer. Try again in a minute."

__all__ = ["ESI_DOWN", "NO_GROUP", "NO_RECORD", "NOT_RECOMMENDED", "endpoint"]
