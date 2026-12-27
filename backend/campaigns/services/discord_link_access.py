"""Whether a linked server's rules still count (issue #3556)."""

from __future__ import annotations

from campaigns.services import disclosure


def link_is_active(link) -> bool:
    """Whether whoever linked the server still could. A link with no one on
    record keeps working, as it does today."""
    # The endpoints package imports every route, which imports the callers.
    # pylint: disable-next=import-outside-toplevel
    from campaigns.endpoints.discord_link_helpers import links_own_server

    user = link.linked_by
    if user is None:
        return True
    return disclosure.is_manager(user, link.campaign) or links_own_server(
        user, link.campaign
    )
