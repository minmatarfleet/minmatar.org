"""GET /me/gates - what the site may show the signed-in user."""

from typing import List

from django.conf import settings
from django.db.models import Q
from ninja import Router, Schema

from authentication import AuthBearer
from eveonline.constants import HOLDING_CORPORATION_TICKER
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EvePlayer
from groups.helpers.feature_access import get_user_feature_codes
from tribes.helpers.executor import user_is_executor_q
from tribes.models import TribeGroup
from universe.access import is_alliance_member
from users.helpers import permissions_of

GATE_SOURCES = ("legacy", "shadow", "features")
DEFAULT_GATE_SOURCE = "legacy"

router = Router(tags=["Authentication"])


class LegacyGatesSchema(Schema):
    permissions: List[str]
    is_superuser: bool


class LedCorporationSchema(Schema):
    corporation_id: int
    name: str


class LedTribeGroupSchema(Schema):
    group_id: int
    tribe_id: int
    name: str


class UserGatesSchema(Schema):
    features: List[str]
    legacy: LegacyGatesSchema
    gate_source: str
    # In the alliance itself: not an associate, a guest or an alumnus.
    is_alliance_member: bool = False
    # Corporations the user is CEO or a director of (not the holding
    # corporation). The main character's corporation comes first when they
    # lead it, then other CEO corporations, then director corporations by
    # name. Navigation links to the first.
    led_corporations: List[LedCorporationSchema] = []
    # Active tribe groups the user is a chief of, or whose tribe they are the
    # chief of (the executor for a tribe without one), by name. Admin lists
    # their settings.
    led_tribe_groups: List[LedTribeGroupSchema] = []


def frontend_gate_source() -> str:
    """Which answer the frontend acts on: legacy, shadow, or features."""
    value = getattr(settings, "FRONTEND_GATE_SOURCE", DEFAULT_GATE_SOURCE)
    return value if value in GATE_SOURCES else DEFAULT_GATE_SOURCE


@router.get(
    "/me/gates",
    summary="Get the features and legacy permissions the site gates on",
    description=(
        "features: every pilot feature code the user may use, evaluated "
        "without a resource. legacy: the permission strings and superuser "
        "flag the site gated on before features. gate_source: which of the "
        "two the site should act on."
    ),
    auth=AuthBearer(),
    response={200: UserGatesSchema},
)
def get_me_gates(request):
    user = request.user
    return UserGatesSchema(
        features=get_user_feature_codes(user),
        legacy=LegacyGatesSchema(
            permissions=sorted(permissions_of(user)),
            is_superuser=user.is_superuser,
        ),
        gate_source=frontend_gate_source(),
        is_alliance_member=is_alliance_member(user),
        led_corporations=led_corporations(user.id),
        led_tribe_groups=led_tribe_groups(user.id),
    )


def led_tribe_groups(user_id: int) -> list[LedTribeGroupSchema]:
    """The groups this user runs. Someone who may manage every group's
    members (`tribes.manage_memberships`) isn't listed all of them."""
    leads = Q(chief_seats__user_id=user_id) | Q(tribe__chief_id=user_id)
    # The executor stands in for the chief of a tribe without one
    # (docs/tribes/interim-chiefs.md).
    is_executor = user_is_executor_q(user_id)
    if is_executor is not None:
        leads |= Q(tribe__chief__isnull=True) & is_executor
    rows = (
        TribeGroup.objects.filter(is_active=True, tribe__is_active=True)
        .filter(leads)
        .order_by("name", "id")
        .values_list("id", "tribe_id", "name")
        .distinct()
    )
    return [
        LedTribeGroupSchema(group_id=group_id, tribe_id=tribe_id, name=name)
        for group_id, tribe_id, name in rows
    ]


def led_corporations(user_id: int) -> list[LedCorporationSchema]:
    corporations = member_corporations().exclude(
        ticker=HOLDING_CORPORATION_TICKER
    )
    ceo_of = set(
        corporations.filter(owned_by_q(user_id, "ceo__")).values_list(
            "corporation_id", flat=True
        )
    )
    rows = (
        corporations.filter(
            owned_by_q(user_id, "ceo__") | owned_by_q(user_id, "directors__")
        )
        .values_list("corporation_id", "name")
        .distinct()
    )
    primary_corporation_id = (
        EvePlayer.objects.filter(user_id=user_id)
        .values_list("primary_character__corporation_id", flat=True)
        .first()
    )
    return [
        LedCorporationSchema(corporation_id=corporation_id, name=name)
        for corporation_id, name in sorted(
            rows,
            key=lambda row: (
                row[0] != primary_corporation_id,
                row[0] not in ceo_of,
                row[1],
            ),
        )
    ]
