"""EVE mail to people invited to a campaign who aren't on the site.

An invite to a character nobody on the site owns is mailed to that
character (``notifications.eve_mail``): what they were added to, by whom,
and a link that signs them in. Someone on the site gets the notification
instead (``roles.notify``, ``coordinators.notify``).

Works on both kinds of invite: a campaign role (``CampaignRoleMember``) and
an invited coordinator (``CampaignCoordinator``).
"""

from __future__ import annotations

from campaigns.models import CampaignCoordinator, CampaignRoleMember
from notifications import eve_mail
from notifications.types.campaigns import CAMPAIGN_COORDINATOR_INVITED_KEY


def _parts(row) -> tuple:
    """The campaign, and the role's kind ("" for a coordinator)."""
    if isinstance(row, CampaignRoleMember):
        return row.role.campaign, row.role.kind
    return row.campaign, ""


def key(row) -> str:
    """One mail per campaign, role and character, so adding someone again,
    or picking them from the coordination Discord, mails nobody twice."""
    campaign, role = _parts(row)
    return (
        f"{CAMPAIGN_COORDINATOR_INVITED_KEY}:{campaign.pk}:"
        f"{role or 'invited'}:{row.character_id}"
    )


def queue(row, *, again: bool = False) -> bool:
    """Mail the invite. ``again`` mails someone who was mailed before."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.discord_posts import POSTING_STATUSES

    campaign, role = _parts(row)
    if not row.character_id or campaign.status not in POSTING_STATUSES:
        return False
    return eve_mail.mail_character(
        row.character_id,
        CAMPAIGN_COORDINATOR_INVITED_KEY,
        {"campaign_id": campaign.pk, "role": role},
        key=key(row),
        again=again,
    )


def states(rows) -> dict[int, eve_mail.MailState]:
    """Each row's mail by row id, for the roster."""
    keys = {row.pk: key(row) for row in rows if row.character_id}
    found = eve_mail.states(keys.values())
    return {
        pk: found.get(name, eve_mail.MailState()) for pk, name in keys.items()
    }


def _join_url(row) -> str:
    """A link to the coordination Discord, for a role holder not on it."""
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services import role_invites

    campaign, role = _parts(row)
    if (
        not role
        or row.source == CampaignRoleMember.Source.DISCORD
        or role_invites.is_on_server(campaign, row.discord_user_id)
    ):
        return ""
    return role_invites.join_url(campaign) or ""


def context(character_id: int, stored: dict) -> dict | None:
    """What the mail says, as it is sent. None when the invite was taken
    back or the campaign is over."""
    # pylint: disable=import-outside-toplevel
    from campaigns.services.coordinators import _inviter_name
    from campaigns.services.discord_posts import (
        POSTING_STATUSES,
        campaign_url,
    )

    role = stored["role"]
    if role:
        row = (
            CampaignRoleMember.objects.filter(
                role__campaign_id=stored["campaign_id"],
                role__kind=role,
                character_id=character_id,
            )
            .select_related("role__campaign", "added_by")
            .first()
        )
    else:
        row = (
            CampaignCoordinator.objects.filter(
                campaign_id=stored["campaign_id"], character_id=character_id
            )
            .select_related("campaign", "invited_by")
            .first()
        )
    if row is None:
        return None
    campaign = _parts(row)[0]
    if campaign.status not in POSTING_STATUSES:
        return None
    return {
        "campaign_name": campaign.name,
        "character_name": row.character_name,
        "inviter": _inviter_name(row.added_by if role else row.invited_by),
        "url": campaign_url(campaign),
        "role": role,
        "scopes": campaign.coordinator_scopes,
        "join_url": _join_url(row),
        # An undisclosed campaign refuses them until the character is added,
        # so the campaign's own link would be a dead end.
        "sign_in_url": eve_mail.sign_in_url(f"/campaigns/{campaign.slug}/"),
    }
