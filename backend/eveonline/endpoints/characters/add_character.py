"""GET /add - add character using EVE Online SSO."""

from typing import Optional
from urllib.parse import urlsplit

from django.contrib.auth.decorators import login_required
from django.utils.http import url_has_allowed_host_and_scheme
from app.links import site_url
from esi.decorators import token_required
from dual_citizens.helpers import asks_public_only
from eveonline.endpoints.characters._helpers import (
    discord_account_mismatch_redirect,
    handle_add_character_esi_callback,
    reset_api_session_if_unbound_for_esi_add,
    set_or_remove_session_value,
)
from eveonline.helpers.characters import scopes_for_token_add
from eveonline.models import EveCharacter
from eveonline.scopes import TokenType, parse_scope_groups
from users.redirects import safe_login_redirect_url

PATH = "add"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Add character using EVE Online SSO",
}


def add_character_return_url(request, url: str) -> str:
    """Where to send the pilot after EVE login: our website or apps, or the
    next add-character step on this API (campaign "Update all" chains them;
    that step checks its own return URL). Anything else would make this an
    open redirect after a real EVE login, so it goes to the account page.
    """
    if (
        isinstance(url, str)
        and urlsplit(url).path.rstrip("/")
        == f"/api/eveonline/characters/{PATH}"
        and urlsplit(url).netloc
        and url_has_allowed_host_and_scheme(url, {request.get_host()})
    ):
        return url
    return safe_login_redirect_url(url, site_url("/account/"))


def add_character(
    request,
    redirect_url: str,
    token_type: Optional[TokenType] = None,
    character_id: str = None,
    account_user_id: Optional[int] = None,
    scope_groups: Optional[str] = None,
    dual_citizen: bool = False,
):
    reset_api_session_if_unbound_for_esi_add(request)
    redirect_url = add_character_return_url(request, redirect_url)
    request.session["redirect_url"] = redirect_url
    set_or_remove_session_value(request, "add_character_id", character_id)
    mismatch = discord_account_mismatch_redirect(
        request, redirect_url, account_user_id
    )
    if mismatch is not None:
        return mismatch

    character = None
    if character_id:
        character = EveCharacter.objects.filter(
            character_id=character_id
        ).first()

    if not token_type:
        if character:
            try:
                token_type = TokenType(character.esi_token_level or "Basic")
            except (ValueError, TypeError):
                token_type = TokenType.BASIC
        else:
            token_type = TokenType.BASIC
    if character_id and token_type == TokenType.PUBLIC:
        token_type = TokenType.BASIC

    extra_groups = parse_scope_groups(scope_groups)
    if dual_citizen or asks_public_only(character):
        # Public scopes only, also when they log in with it again.
        token_type = TokenType.PUBLIC
        extra_groups = []
    set_or_remove_session_value(
        request,
        "add_scope_groups",
        [group.value for group in extra_groups],
    )
    scopes = scopes_for_token_add(character, token_type, extra_groups)

    @login_required()
    @token_required(scopes=scopes, new=True)
    def wrapped(request, token):
        return handle_add_character_esi_callback(
            request, token, token_type, dual_citizen
        )

    return wrapped(request)  # pylint: disable=no-value-for-parameter
