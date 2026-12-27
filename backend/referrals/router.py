import logging
import hashlib
import hmac

from typing import List
from ninja import Router
from pydantic import BaseModel, Field
from django.conf import settings
from django.contrib.auth.models import User
from django.db.models import Count
from django.shortcuts import redirect

from app.client_ip import client_ip as client_ip_of
from app.errors import ErrorResponse
from app.links import site_url
from authentication import AuthBearer

from .models import PAGE_MAX_LENGTH, ReferralClick
from .pages import describe

router = Router(tags=["Referral Links"])

log = logging.getLogger(__name__)


# How many pages /stats names; the rest are counted together.
MAX_LISTED_PAGES = 100


class LinkInfo(BaseModel):
    name: str
    link: str = ""
    target: str = ""


class LinkStats(BaseModel):
    """One page's views. ``name`` is the page as it was recorded: its address,
    or a short name the website knows. It is empty when the pilot can't open
    the page any more, since the address of a campaign can say its name."""

    name: str
    user_id: int = 0
    referrals: int = 0
    # Such as "fit" or "fleet"; null for a page the website names itself;
    # "more" for the pages past the most viewed, counted together.
    kind: str | None = None
    title: str | None = None


class ReferralRecord(BaseModel):
    page: str = Field(max_length=PAGE_MAX_LENGTH)
    user_id: int
    client_ip: str


LINK_PATHS = {
    "Corps": "/alliance/corporations/list/",
    "Freight": "/market/freight/standard/",
    "Plexing": "/learning/guides/faction-warfare-plexing/",
    "Advantage": "/learning/guides/faction-warfare-advantage/",
}


def referral_links() -> List[LinkInfo]:
    """Referral pages, pointing at this environment's website."""
    return [
        LinkInfo(name=name, target=site_url(path))
        for name, path in LINK_PATHS.items()
    ]


@router.get("", description="Redirect referral link to final destination")
def referral_redirect(request, page: str, code: str):

    user_id = user_id_from_code(code)
    client_ip = client_ip_of(request)
    client_id = hash_client_ip(client_ip)

    log.info(
        "Referral code=%s, user=%s, page=%s, client=%s",
        code,
        user_id,
        page,
        client_id,
    )

    target = ""
    for link in referral_links():
        if page.lower() == link.name.lower():
            target = link.target

    if target == "":
        log.info("Could not find target for %s", page)
        return redirect(site_url("/badreferral"))
    record_click(page, user_id, client_id)
    return redirect(target)


def user_id_from_code(code: str) -> int | None:
    """The user a referral code names, or None when it names no one.

    Very rudimentary masking of the user id. The prefix ("Q") names the
    algorithm: code = user_id * 83 + 7.
    """
    if code[:1] != "Q":
        return None
    try:
        user_id, remainder = divmod(int(code[1:]) - 7, 83)
    except ValueError:
        return None
    if remainder or user_id <= 0:
        return None
    return user_id


def record_click(page: str, user_id: int | None, identifier: str) -> bool:
    """Count one click for the user the link belongs to, if they exist.

    A link from a deleted account still takes the visitor to the page; it
    just counts for no one (MINMATAR-REST-API-JS).
    """
    if user_id is None or not User.objects.filter(pk=user_id).exists():
        log.info("Referral for unknown user %s not recorded", user_id)
        return False
    ReferralClick.objects.get_or_create(
        page=page, user_id=user_id, identifier=identifier
    )
    return True


def hash_client_ip(client_ip):
    hasher = hashlib.sha256()
    hasher.update(str.encode(client_ip))
    client_id = hasher.hexdigest()
    return client_id


# The Astro server records referral visits on behalf of the visitor, so it
# sends the visitor's address in the body and proves who it is with the
# secret both apps share.
SHARED_SECRET_HEADER = "X-Shared-Secret"


def is_frontend_server(request) -> bool:
    expected = getattr(settings, "SHARED_SECRET", "") or ""
    supplied = request.headers.get(SHARED_SECRET_HEADER, "")
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode(), expected.encode())


@router.post(
    "",
    description="Record use of a referral link (frontend server only)",
    response={201: str, 403: ErrorResponse},
)
def record_referral(request, referral: ReferralRecord) -> str:
    if not is_frontend_server(request):
        return 403, ErrorResponse(detail="Not permitted")
    record_click(
        referral.page, referral.user_id, hash_client_ip(referral.client_ip)
    )
    return 201, "OK"


@router.get(
    "/links",
    response={
        200: List[LinkInfo],
        403: ErrorResponse,
    },
    description="Show referral links for user",
    auth=AuthBearer(),
)
def get_user_links(request) -> List[LinkInfo]:
    code = "Q" + str(request.user.id * 83 + 7)
    userlinks = []
    for link in referral_links():
        userlink = LinkInfo(
            name=link.name,
            link=request.build_absolute_uri("/api/referrals")
            + "?code="
            + code
            + "&page="
            + link.name,
            target=link.target,
        )

        userlinks.append(userlink)
    return userlinks


@router.get(
    "/stats",
    response={
        200: List[LinkStats],
        403: ErrorResponse,
    },
    description="Show referral stats for user",
    auth=AuthBearer(),
)
def get_link_stats(request) -> List[LinkStats]:
    counts = list(
        ReferralClick.objects.filter(user_id=request.user.id)
        .values_list("page")
        .annotate(views=Count("id"))
        .order_by("-views", "page")
    )
    views = dict(counts[:MAX_LISTED_PAGES])
    more = sum(count for _, count in counts[MAX_LISTED_PAGES:])
    described = describe(request, views)
    stats = []
    for page, count in views.items():
        shared = described[page]
        hidden = shared.kind is not None and shared.name is None
        stats.append(
            LinkStats(
                name="" if hidden else page,
                referrals=count,
                kind=shared.kind,
                title=shared.name or None,
            )
        )
    if more:
        stats.append(LinkStats(name="", referrals=more, kind="more"))
    return stats
