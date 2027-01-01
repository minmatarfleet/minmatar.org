"""Eve mail to people invited to a campaign who aren't on the site.

A Discord DM needs an account here, and an Eve mail doesn't: it reaches any
character. So an invite to a character nobody on the site owns is mailed to
that character: what they were added to, by whom, and a link that signs
them in and adds the character. Someone who is on the site gets the
notification instead (``roles.notify``, ``coordinators.notify``), with an
Eve mail of its own.

Works on both kinds of invite: a campaign role (``CampaignRoleMember``) and
an invited coordinator (``CampaignCoordinator``). Each row keeps when it was
mailed and why a mail failed.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from urllib.parse import urlencode

from django.db import transaction
from django.utils import timezone

from app.links import site_url
from campaigns.models import CampaignCoordinator, CampaignRoleMember

logger = logging.getLogger(__name__)

ROLE = "role"
COORDINATOR = "coordinator"
MODELS = {ROLE: CampaignRoleMember, COORDINATOR: CampaignCoordinator}

# The same person isn't mailed the same invite again sooner than this.
COOLDOWN = timedelta(hours=1)

REFUSED = (
    "EVE refused the mail: they charge for mail from people they don't know."
)
FAILED = "The EVE mail couldn't be sent. Try again later."


def _kind(row) -> str:
    return ROLE if isinstance(row, CampaignRoleMember) else COORDINATOR


def _campaign(row):
    return row.role.campaign if _kind(row) == ROLE else row.campaign


def sign_in_url(campaign) -> str:
    """Discord sign-in, then EVE's login to add the character, then the
    campaign. An undisclosed campaign refuses them until the character is
    added, so the campaign's own link would be a dead end."""
    add_character = "/redirects/add_character_init?" + urlencode(
        {"redirect": f"/campaigns/{campaign.slug}/"}
    )
    return site_url(
        "/redirects/auth_init?" + urlencode({"redirect_url": add_character})
    )


def recently_mailed(row) -> bool:
    return bool(row.mailed_at and row.mailed_at > timezone.now() - COOLDOWN)


def queue(row, *, again: bool = False) -> bool:
    """Mail the invite once the row is saved. ``again`` mails someone who
    was mailed before."""
    # pylint: disable=import-outside-toplevel
    from campaigns.services.discord_posts import POSTING_STATUSES
    from campaigns.tasks import mail_campaign_invite

    if not row.character_id:
        return False
    if _campaign(row).status not in POSTING_STATUSES:
        return False
    if recently_mailed(row) or (row.mailed_at and not again):
        return False
    kind, row_id = _kind(row), row.pk

    def enqueue() -> None:
        # The invite is saved: the roster offers the mail again.
        try:
            mail_campaign_invite.delay(kind, row_id)
        except Exception:  # pylint: disable=broad-except
            logger.warning("Could not queue the mail for %s %s", kind, row_id)

    transaction.on_commit(enqueue)
    return True


def _join_url(row) -> str:
    """A link to the coordination Discord, for a role holder not on it."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services import role_invites

    if (
        _kind(row) != ROLE
        or row.source == CampaignRoleMember.Source.DISCORD
        or role_invites.is_on_server(_campaign(row), row.discord_user_id)
    ):
        return ""
    return role_invites.join_url(_campaign(row)) or ""


def send(kind: str, row_id: int) -> bool:
    """Send one invite's mail. Raises ``ChannelSendError`` when it is worth
    trying again; any other failure is kept on the row."""
    # pylint: disable=import-outside-toplevel
    from campaigns.services.coordinators import _inviter_name, _owner
    from campaigns.services.discord_posts import (
        POSTING_STATUSES,
        campaign_url,
    )
    from notifications.channels import (
        ChannelSendError,
        EveMailRefused,
        send_eve_mail_to_character,
    )
    from notifications.types.campaigns import render_coordinator_invited

    row = MODELS[kind].objects.filter(pk=row_id).first()
    if row is None or not row.character_id or recently_mailed(row):
        return False
    campaign = _campaign(row)
    # Signed in since: they got the notification.
    if campaign.status not in POSTING_STATUSES or _owner(row.character_id):
        return False
    payload = render_coordinator_invited(
        {
            "campaign_name": campaign.name,
            "character_name": row.character_name,
            "inviter": _inviter_name(
                row.added_by if kind == ROLE else row.invited_by
            ),
            "url": campaign_url(campaign),
            "role": row.role.kind if kind == ROLE else "",
            "scopes": campaign.coordinator_scopes,
            "join_url": _join_url(row),
            "sign_in_url": sign_in_url(campaign),
        }
    )
    try:
        send_eve_mail_to_character(
            row.character_id, payload["subject"], payload["eve_mail_body"]
        )
    except EveMailRefused:
        give_up(kind, row_id, REFUSED)
        return False
    except ChannelSendError as error:
        if error.retryable:
            raise
        logger.warning("Invite mail for %s %s failed: %s", kind, row_id, error)
        give_up(kind, row_id, FAILED)
        return False
    MODELS[kind].objects.filter(pk=row_id).update(
        mailed_at=timezone.now(), mail_error=None
    )
    return True


def give_up(kind: str, row_id: int, reason: str) -> None:
    MODELS[kind].objects.filter(pk=row_id).update(mail_error=reason)
