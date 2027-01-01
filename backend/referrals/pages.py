"""What a shared page is, and its name for the pilot who shared it.

Shared pages are recorded under their address, such as
``/ships/fittings/normal/12/`` (``share_page`` in the website's
``src/helpers/share_pages.ts``). Names are looked up when the list is read,
with the same checks as the page itself: a name can say something its viewers
aren't allowed to see any more.

Pages that are the same for everyone (Universe, a guide) are named by the
website, as are the older records, which hold a page's short name.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable

from django.http import Http404

from achievements.helpers.access import pilot_by_main
from battlereports.models import BattleReport
from battlereports.services import access as battle_report_access
from campaigns.endpoints.public import _get as get_campaign
from campaigns.services import disclosure
from eveonline.helpers.corporations.slugs import corporation_for_slug
from eveonline.models import EveAlliance, EveCorporation
from fittings.helpers import doctrine_specs
from fittings.models import EveDoctrine, EveFitting
from fleets.endpoints.helpers import _fleet_authorized
from fleets.helpers.private_visibility import private_fleet_visible_to
from fleets.models import EveFleet
from groups.helpers.feature_access import can_use_feature, feature_batch
from industry.models import IndustryProduct
from intel.models import IntelEntity, IntelReport
from intel.standings.access import viewer_for
from learning.models import Certificate
from posts.models import EvePost
from posts.router import _may_see_unpublished
from structures import locations
from tribes.helpers.publishing import post_visible_to
from tribes.models import Tribe, TribeGroup

# The pilot can open the page, by key; a page left out can't be opened.
Names = dict[str, str]


def _by_id(queryset, keys) -> list:
    return list(queryset.filter(pk__in=[int(key) for key in keys]))


def _fits(request, keys) -> Names:
    return {str(f.pk): f.name for f in _by_id(EveFitting.objects, keys)}


def _doctrines(request, keys) -> Names:
    return {
        str(doctrine.pk): doctrine.name
        for doctrine in _by_id(EveDoctrine.all_objects, keys)
        if not (doctrine.retired and doctrine_specs.never_approved(doctrine))
    }


def _posts(request, keys) -> Names:
    posts = _by_id(EvePost.objects.select_related("host_group__tribe"), keys)
    return {
        str(post.pk): post.title
        for post in posts
        if (
            post.state == "published"
            or _may_see_unpublished(request.user, post)
        )
        and post_visible_to(request.user, post)
    }


def _corporations(request, keys) -> Names:
    names = {}
    for key in keys:
        corporation = (
            EveCorporation.objects.filter(corporation_id=int(key)).first()
            if key.isdigit()
            else corporation_for_slug(key)
        )
        if corporation:
            names[key] = corporation.name
    return names


def _tribes(request, keys) -> Names:
    return {str(t.pk): t.name for t in _by_id(Tribe.objects, keys)}


def _tribe_groups(request, keys) -> Names:
    return {str(g.pk): g.name for g in _by_id(TribeGroup.objects, keys)}


def _campaigns(request, keys) -> Names:
    names = {}
    for key in keys:
        try:
            campaign = get_campaign(request, key)
        except Http404:
            continue
        names[key] = disclosure.display_name(campaign, request.user)
    return names


def _battle_reports(request, keys) -> Names:
    return {
        report.slug: report.title
        for report in BattleReport.objects.filter(slug__in=keys)
        if battle_report_access.may_view(request.user, report)
    }


def _dscans(request, keys) -> Names:
    if not can_use_feature(request.user, "intel.view"):
        return {}
    return dict(
        IntelReport.objects.filter(public_id__in=keys).values_list(
            "public_id", "system_name"
        )
    )


def _fleets(request, keys) -> Names:
    fleets = _by_id(EveFleet.objects.select_related("host_group"), keys)
    return {
        str(fleet.pk): fleet.objective or f"Fleet {fleet.pk}"
        for fleet in fleets
        if private_fleet_visible_to(request.user, fleet)
        and _fleet_authorized(request, fleet)
    }


def _certificates(request, keys) -> Names:
    return dict(
        Certificate.objects.filter(slug__in=keys, published=True).values_list(
            "slug", "title"
        )
    )


def _pilots(request, keys) -> Names:
    names = {}
    for key in keys:
        player, refused = pilot_by_main(request.user, int(key))
        if not refused:
            names[key] = player.primary_character.character_name
    return names


def _products(request, keys) -> Names:
    products = _by_id(IndustryProduct.objects.select_related("eve_type"), keys)
    return {str(product.pk): product.eve_type.name for product in products}


def _structures(request, keys) -> Names:
    visible = locations.visible_locations(request.user)
    return {
        str(place.location_id): place.short_name or place.location_name
        for place in visible.filter(location_id__in=[int(k) for k in keys])
    }


def _standings(request, keys) -> Names:
    """Keys are the group's kind and EVE id, as in ``alliance/<id>``."""
    if not viewer_for(request.user).can_view:
        return {}
    ids = [int(key.split("/")[1]) for key in keys]
    return {
        f"{entity.kind}/{entity.eve_id}": entity.name
        for entity in IntelEntity.objects.filter(eve_id__in=ids)
    }


def _capitals(request, keys) -> Names:
    if not can_use_feature(request.user, "intel.capitals"):
        return {}
    alliances = EveAlliance.objects.filter(
        alliance_id__in=[int(key) for key in keys]
    )
    return {str(alliance.alliance_id): alliance.name for alliance in alliances}


@dataclass(frozen=True)
class PageKind:
    kind: str
    # The group named ``key`` is what ``names`` is given.
    pattern: re.Pattern
    names: Callable[..., Names]


PAGE_KINDS = [
    PageKind(kind, re.compile(pattern, re.ASCII), names)
    for kind, pattern, names in [
        ("fit", r"/ships/fittings/normal/(?P<key>\d{1,18})/", _fits),
        ("doctrine", r"/ships/doctrines/(?P<key>\d{1,18})/", _doctrines),
        (
            "post",
            r"/alliance/propaganda/(?P<key>\d{1,18})/",
            _posts,
        ),
        (
            "corporation",
            r"/alliance/corporations/(?P<key>[a-z0-9-]+)/",
            _corporations,
        ),
        ("tribe", r"/alliance/tribes/(?P<key>\d{1,18})/", _tribes),
        (
            "tribe_group",
            r"/alliance/tribes/\d{1,18}/(?P<key>\d{1,18})/",
            _tribe_groups,
        ),
        ("pilot", r"/alliance/pilots/(?P<key>\d{1,18})/", _pilots),
        ("campaign", r"/campaigns/(?P<key>[\w-]+)/", _campaigns),
        ("battle_report", r"/brs/(?P<key>[\w-]+)/", _battle_reports),
        ("dscan", r"/dscan/(?P<key>[\w-]+)/", _dscans),
        (
            "fleet",
            r"/fleets/(?:upcoming|history)/(?P<key>\d{1,18})/",
            _fleets,
        ),
        (
            "certificate",
            r"/learning/certificates/(?P<key>[\w-]+)/",
            _certificates,
        ),
        ("product", r"/industry/products/(?P<key>\d{1,18})/", _products),
        ("structure", r"/structures/(?P<key>\d{1,18})/", _structures),
        (
            "standing",
            # Affiliations was under /intel/ until January 2027.
            r"/(?:universe|intel)/affiliations/(?P<key>(?:alliance|corporation)/\d{1,18})/",
            _standings,
        ),
        ("capitals", r"/intel/capitals/(?P<key>\d{1,18})/", _capitals),
    ]
]


@dataclass(frozen=True)
class SharedPage:
    """``kind`` is None for a page the website names. ``name`` is None when
    the pilot can't open the page, and "" when it has no name of its own."""

    kind: str | None = None
    name: str | None = None


def describe(request, pages) -> dict[str, SharedPage]:
    """Each recorded page's kind, and its name if the pilot can open it."""
    found = {}
    wanted = defaultdict(dict)
    for page in pages:
        for page_kind in PAGE_KINDS:
            match = page_kind.pattern.fullmatch(page)
            if match:
                wanted[page_kind][page] = match["key"]
                break
        else:
            found[page] = SharedPage()
    with feature_batch(request.user):
        for page_kind, keys in wanted.items():
            names = page_kind.names(request, set(keys.values()))
            for page, key in keys.items():
                found[page] = SharedPage(page_kind.kind, names.get(key))
    return found
