"""Who may connect to Mumble, and with what rights: every rule lives here.

``voice_record(character_id)`` is the only entry point. It reads standing
access from existing data (affiliation, features, the Capitals tribe,
active campaigns' allies, personal exemptions) and
fleet-scoped access from stored ``VoiceGrant`` rows, and returns what the
voice service needs at login and on every reconcile.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import timezone

from campaigns.models import (
    CampaignParty,
    CampaignStatus,
    PartyKind,
    PartySide,
)
from eveonline.helpers.characters.identity import (
    owned_by_q,
    primary_character_for_user,
    primary_characters_for_users,
)
from eveonline.models import EveCharacter
from fleets.endpoints.helpers import is_strategic_fc
from groups.helpers.feature_access import can_use_feature
from tribes.helpers.group_code import CAPITAL_GROUP_CODES
from tribes.models import TribeGroupMembership
from voice import channels, tickers
from voice.models import (
    VoiceBan,
    VoiceChannelLease,
    VoiceExemption,
    VoiceGrant,
    VoiceIdentity,
)

RECORD_VERSION = 1

REASON_OK = "ok"
REASON_BANNED = "banned"
REASON_NO_ACCESS = "no_access"
REASON_NOT_MAIN = "not_main"


@dataclass
class BranchAccess:
    fleet_id: int
    lease_id: int
    groups: list[str] = field(default_factory=list)
    placement: str = channels.MAINLINE
    commander: bool = False
    # Part of this fleet (running it, in it, volunteered), not just standing
    # access as an FC or capital pilot.
    part_of_fleet: bool = False


@dataclass
class VoiceRecord:
    character_id: int
    identity_id: int | None
    display_name: str
    admitted: bool
    banned: bool
    reason: str
    server_groups: list[str]
    branches: dict[str, BranchAccess]
    preferred_branch: int | None
    version: int = RECORD_VERSION

    def to_json(self) -> dict:
        data = asdict(self)
        data["branches"] = {
            key: asdict(value) for key, value in self.branches.items()
        }
        return data


def _character(character_id: int):
    return (
        EveCharacter.objects.filter(character_id=character_id)
        .select_related("user", "token")
        .first()
    )


def _owner_user_id(character) -> int | None:
    """The site account a character belongs to, also when only its ESI
    token links it (legacy characters)."""
    if character is None:
        return None
    if character.user_id:
        return character.user_id
    token = character.token if character.token_id else None
    return token.user_id if token is not None else None


def owner_user_id(character_id: int) -> int | None:
    return _owner_user_id(_character(character_id))


def main_character_ids(character_ids) -> dict[int, int]:
    """Character id -> the main of the account it belongs to.

    Voice is main-only: fleet access earned on an alt goes to the main.
    Characters without an account, or on an account without a main, map to
    themselves.
    """
    ids = {int(c) for c in character_ids if c}
    if not ids:
        return {}
    owners = {}
    for character in EveCharacter.objects.filter(
        character_id__in=ids
    ).select_related("token"):
        owner = _owner_user_id(character)
        if owner:
            owners[int(character.character_id)] = owner
    mains = {
        user_id: int(main.character_id)
        for user_id, main in primary_characters_for_users(
            set(owners.values())
        ).items()
    }
    return {
        character_id: mains.get(owners.get(character_id), character_id)
        for character_id in ids
    }


def display_name(
    character_id: int,
    fallback: str = "",
    corporation_id: int | None = None,
    *,
    identity=None,
    alliance_id: int | None = None,
) -> str:
    """``[TICKER] Character``: the alliance ticker, or the corporation's
    when the pilot has no alliance (``voice.tickers``).

    ``corporation_id`` and ``alliance_id`` are the guest's affiliation from
    sign-in, used when the site has no row for the character.
    """
    character = _character(character_id)
    name = (character.character_name if character else "") or fallback
    if not name:
        name = str(character_id)
    if character is not None and character.corporation_id:
        corporation_id = character.corporation_id
        alliance_id = character.alliance_id
    ticker = tickers.ticker_for(
        alliance_id=alliance_id,
        corporation_id=corporation_id,
        identity=identity,
    )
    return f"[{ticker}] {name}" if ticker else name


def is_banned(character_id: int) -> bool:
    """A ban on a character covers every character of its account, so
    switching main does not lift it."""
    bans = VoiceBan.active()
    if bans.filter(character_id=character_id).exists():
        return True
    owner = _owner_user_id(_character(int(character_id)))
    if owner is None:
        return False
    account_characters = EveCharacter.objects.filter(owned_by_q(owner)).values(
        "character_id"
    )
    return bans.filter(character_id__in=account_characters).exists()


def is_exempt(character_id: int, now=None) -> bool:
    return (
        VoiceExemption.active(now).filter(character_id=character_id).exists()
    )


def _in_capital_group(user) -> bool:
    """An active member of a capital hull group, whichever tribe holds it."""
    return TribeGroupMembership.objects.filter(
        user=user,
        status=TribeGroupMembership.STATUS_ACTIVE,
        tribe_group__is_active=True,
        tribe_group__tribe__is_active=True,
        tribe_group__code__in=CAPITAL_GROUP_CODES,
    ).exists()


def standing_access(user) -> dict[str, bool]:
    """Access that comes from who the pilot is, not from a fleet."""
    if user is None or not user.is_active:
        return {
            "community": False,
            "commander": False,
            "capitals": False,
            "admin": False,
        }
    return {
        "community": can_use_feature(user, "voice.join"),
        "commander": can_use_feature(user, "voice.commander"),
        "capitals": _in_capital_group(user),
        "admin": can_use_feature(user, "voice.admin") or is_strategic_fc(user),
    }


def _active_grants(character_id: int, now):
    return VoiceGrant.objects.filter(character_id=character_id).exclude(
        expires_at__lte=now
    )


def _ally_campaign_ids(*, character_id, corporation_id, alliance_id) -> set:
    """Active campaigns that list this pilot as an ally.

    Character, corporation and alliance entries count; faction entries never
    grant access.
    """
    match = Q(kind=PartyKind.CHARACTER, character_id=character_id)
    if corporation_id:
        match |= Q(kind=PartyKind.CORPORATION, corporation_id=corporation_id)
    if alliance_id:
        match |= Q(kind=PartyKind.ALLIANCE, alliance_id=alliance_id)
    return set(
        CampaignParty.objects.filter(
            match,
            side=PartySide.ALLY,
            campaign__status=CampaignStatus.ACTIVE,
        ).values_list("campaign_id", flat=True)
    )


def _allied_fleet_ids(leases, ally_campaigns: set) -> set:
    """Leased fleets of the campaigns the pilot is an ally of."""
    return {
        fleet_id
        for fleet_id, lease in leases.items()
        if lease.fleet.campaign_id in ally_campaigns
    }


def _placement(lease, *, commander: bool, grants: list) -> str:
    """First match wins: Command, Logistics, the FC's wing mapping, Mainline.

    Capitals and FAX go to Mainline too, so placement never reveals them.
    """
    if commander:
        return channels.COMMAND
    if any(grant.logistics for grant in grants):
        return channels.LOGISTICS
    mapping = lease.wing_channels or {}
    for grant in grants:
        if grant.wing_id is None:
            continue
        channel = mapping.get(str(grant.wing_id))
        if channel in channels.BRANCH_SUBCHANNELS:
            return channel
    return channels.MAINLINE


def _is_main(owner, character_id: int) -> bool:
    """Only an account's main may connect. A character with no site
    account (a guest) counts as its own main."""
    if owner is None:
        return True
    main = primary_character_for_user(owner)
    return main is not None and int(main.character_id) == character_id


def voice_record(character_id: int, *, now=None) -> VoiceRecord:
    now = now or timezone.now()
    character_id = int(character_id)
    identity = VoiceIdentity.objects.filter(character_id=character_id).first()
    character = _character(character_id)
    name = display_name(
        character_id,
        identity.character_name if identity else "",
        identity.corporation_id if identity else None,
        identity=identity,
        alliance_id=identity.alliance_id if identity else None,
    )

    banned = is_banned(character_id)
    owner = User.objects.filter(pk=_owner_user_id(character)).first()
    if banned or not _is_main(owner, character_id):
        return VoiceRecord(
            character_id=character_id,
            identity_id=identity.id if identity else None,
            display_name=name,
            admitted=False,
            banned=banned,
            reason=REASON_BANNED if banned else REASON_NOT_MAIN,
            server_groups=[],
            branches={},
            preferred_branch=None,
        )

    standing = standing_access(owner)
    leases = {
        lease.fleet_id: lease
        for lease in VoiceChannelLease.active()
        .select_related("fleet")
        .order_by("branch")
    }

    ally_campaigns = _ally_campaign_ids(
        character_id=character_id,
        corporation_id=(
            (character.corporation_id if character else None)
            or (identity.corporation_id if identity else None)
        ),
        alliance_id=(
            (character.alliance_id if character else None)
            or (identity.alliance_id if identity else None)
        ),
    )
    # An ally of an active campaign gets the community's voice (Lobby, Open
    # 1-2, Fleet 1), like alliance members, and that campaign's fleets.
    if ally_campaigns:
        standing["community"] = True
    # A personal exemption (added by ops) gives the same community voice.
    if not standing["community"] and is_exempt(character_id, now):
        standing["community"] = True
    allied_fleets = _allied_fleet_ids(leases, ally_campaigns)

    grants_by_fleet: dict[int, list] = {}
    for grant in _active_grants(character_id, now):
        if grant.fleet_id in leases:
            grants_by_fleet.setdefault(grant.fleet_id, []).append(grant)

    branches: dict[str, BranchAccess] = {}
    for fleet_id, lease in leases.items():
        grants = grants_by_fleet.get(fleet_id, [])
        allied = fleet_id in allied_fleets
        if not (
            grants or allied or standing["commander"] or standing["capitals"]
        ):
            continue
        roles = {grant.role for grant in grants}
        commander = standing["commander"] or VoiceGrant.ROLE_COMMANDER in roles
        capitals = (
            commander
            or standing["capitals"]
            or VoiceGrant.ROLE_CAPITAL in roles
        )
        groups = [channels.GROUP_FLEET]
        if commander:
            groups.append(channels.GROUP_COMMANDERS)
        if capitals:
            groups.append(channels.GROUP_CAPITALS)
        branches[str(lease.branch)] = BranchAccess(
            fleet_id=fleet_id,
            lease_id=lease.id,
            groups=groups,
            placement=_placement(lease, commander=commander, grants=grants),
            commander=commander,
            part_of_fleet=any(
                grant.source in VoiceGrant.PART_OF_FLEET for grant in grants
            ),
        )

    server_groups = []
    if standing["community"]:
        server_groups.append(channels.GROUP_COMMUNITY)
    if standing["admin"]:
        server_groups.append(channels.GROUP_VOICEADMIN)

    admitted = bool(standing["community"] or branches)
    return VoiceRecord(
        character_id=character_id,
        identity_id=identity.id if identity else None,
        display_name=name,
        admitted=admitted,
        banned=False,
        reason=REASON_OK if admitted else REASON_NO_ACCESS,
        server_groups=server_groups,
        branches=branches,
        preferred_branch=_preferred_branch(branches, len(leases)),
    )


def _preferred_branch(branches: dict[str, BranchAccess], lease_count: int):
    """Which fleet placement uses when the pilot may enter several.

    A fleet they're part of wins; otherwise the only active Mumble fleet;
    otherwise none, and they pick.
    """
    part_of = sorted(
        int(key) for key, b in branches.items() if b.part_of_fleet
    )
    if part_of:
        return part_of[0]
    if lease_count == 1 and len(branches) == 1:
        return int(next(iter(branches)))
    return None
