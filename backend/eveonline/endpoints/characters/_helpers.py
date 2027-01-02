"""Shared helpers for character endpoints."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.contrib.auth import logout
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect
from esi.models import CallbackRedirect, Token

from app.errors import create_error_id
from audit.models import AuditEntry
from applications.models import EveCorporationApplication
from eveonline import character_sync
from eveonline.client import live_esi_allowed
from eveonline.constants import FL33T_MEMBER_ALLIANCE_IDS
from eveonline.endpoints.characters.schemas import UserCharacter
from eveonline.helpers.characters import (
    character_changed_owner,
    merge_scope_groups,
    scope_groups_granted,
    set_primary_character,
    user_primary_character,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterLog,
    EveCorporation,
    EveTag,
)
from eveonline.scopes import (
    parse_scope_groups,
    scope_group,
    TokenType,
    token_type_str,
)
from groups.helpers import PEOPLE_TEAM, TECH_TEAM, user_in_team

logger = logging.getLogger(__name__)

ESI_ADD_READY_SESSION_KEY = "esi_add_ready"
ESI_ACCOUNT_USER_ID_SESSION_KEY = "esi_account_user_id"


def eve_login_in_progress(request) -> bool:
    """Whether this session has an EVE login it must survive to finish."""
    session_key = request.session.session_key
    return bool(
        session_key
        and CallbackRedirect.objects.filter(session_key=session_key).exists()
    )


def reset_api_session_if_unbound_for_esi_add(request) -> None:
    """Drop a leftover API Django session before ESI SSO.

    Frontend login is JWT on my.minmatar.org. Add-character uses a Django
    session on the API host. A leftover session from another Discord login
    in the same browser attaches ESI tokens to that user while Account
    (JWT) stays empty.

    Never log out while an ESI CallbackRedirect exists for this session —
    that would drop the in-flight SSO return.
    """
    if eve_login_in_progress(request):
        return
    if request.session.get(ESI_ADD_READY_SESSION_KEY):
        return
    if getattr(request.user, "is_authenticated", False):
        logout(request)
    request.session[ESI_ADD_READY_SESSION_KEY] = True


def discord_account_mismatch_redirect(
    request, redirect_url: str, account_user_id=None
):
    """Stop ESI if the API Discord session is not the frontend JWT user.

    Every link says which site account it adds for (``account_user_id``);
    one that does not is refused, so a character is never attached to
    whichever account the API session happens to hold.

    A mismatch also ends the API session, unless an EVE login is in
    progress on it: the website's logout never clears it, so keeping it
    would refuse every later try without asking Discord again.
    """
    if account_user_id is not None:
        request.session[ESI_ACCOUNT_USER_ID_SESSION_KEY] = int(account_user_id)
    expected = request.session.get(ESI_ACCOUNT_USER_ID_SESSION_KEY)
    if expected is None:
        return redirect(
            redirect_with_params(redirect_url, error="missing_account")
        )
    if not getattr(request.user, "is_authenticated", False):
        return None
    if request.user.id == int(expected):
        return None
    logger.warning(
        "Add-character Discord session user %s != frontend account user %s",
        request.user.id,
        expected,
    )
    if not eve_login_in_progress(request):
        logout(request)
    return redirect(
        redirect_with_params(redirect_url, error="wrong_discord_account")
    )


def owner_for_added_character(request, token: Token) -> User | None:
    """Website user who completed add-character, not whoever django-esi stored."""
    if getattr(request.user, "is_authenticated", False):
        return request.user
    return token.user


def can_manage_tags(user: User, character: EveCharacter) -> bool:
    if character.user == user:
        return True
    if user.is_superuser:
        return True
    if user_in_team(user, TECH_TEAM) or user_in_team(user, PEOPLE_TEAM):
        return True
    return False


def tags_exist(tag_ids: Iterable[int]) -> bool:
    wanted = set(tag_ids)
    return EveTag.objects.filter(id__in=wanted).count() == len(wanted)


def outdated_scope_labels(
    char: EveCharacter,
    scopes: set[str] | None = None,
    rollouts: list | None = None,
) -> list[str]:
    """What a new login would add to this working token (ESI health).

    The one "Needs refresh" test: the account page and the campaign
    readiness table both read it. Pass ``scopes`` and ``rollouts`` when
    checking many characters at once to skip the per-character queries.
    """
    # pylint: disable=import-outside-toplevel
    from esi_health.models import ScopeRollout
    from esi_health.services import missing_scope_labels, token_scopes

    if not char.token_id or char.esi_suspended:
        return []
    if scopes is None:
        scopes = token_scopes([char.token_id]).get(char.token_id, set())
    if rollouts is None:
        rollouts = list(ScopeRollout.objects.all())
    return missing_scope_labels(char, scopes, rollouts)


def is_primary(char: EveCharacter, primary: EveCharacter | None) -> bool:
    return bool(primary and char == primary)


def user_has_pending_or_rejected_application(user) -> bool:
    return (
        EveCorporationApplication.objects.filter(user=user)
        .exclude(status="accepted")
        .exists()
    )


def alliance_name(alliance_id: int | None) -> str | None:
    """The alliance's name from our EveAlliance rows, or None."""
    if not alliance_id:
        return None
    return (
        EveAlliance.objects.filter(alliance_id=alliance_id)
        .values_list("name", flat=True)
        .first()
    )


@dataclass(frozen=True)
class CharacterLookups:
    """What build_character_response reads about its characters, read once
    for all of them instead of per character."""

    corporation_names: dict[int, str]
    alliance_names: dict[int, str]
    token_scopes: dict[int, set[str]]
    rollouts: list
    # EVE ids of the ones linked as their pilot's dual citizen character.
    dual_citizen_ids: set[int]

    @classmethod
    def load(cls, characters: Iterable[EveCharacter]) -> "CharacterLookups":
        # pylint: disable=import-outside-toplevel
        from dual_citizens.helpers import linked_character_ids
        from esi_health.models import ScopeRollout
        from esi_health.services import token_scopes

        characters = list(characters)
        return cls(
            corporation_names=dict(
                EveCorporation.objects.filter(
                    corporation_id__in={c.corporation_id for c in characters}
                    - {None}
                ).values_list("corporation_id", "name")
            ),
            alliance_names=dict(
                EveAlliance.objects.filter(
                    alliance_id__in={c.alliance_id for c in characters}
                    - {None}
                ).values_list("alliance_id", "name")
            ),
            token_scopes=token_scopes(
                {
                    c.token_id
                    for c in characters
                    if c.token_id and not c.esi_suspended
                }
            ),
            rollouts=list(ScopeRollout.objects.all()),
            dual_citizen_ids=linked_character_ids(
                {c.user_id for c in characters} - {None}
            ),
        )


def build_character_response(
    char: EveCharacter,
    primary: EveCharacter | None,
    lookups: CharacterLookups | None = None,
):
    """Pass ``lookups`` when building several characters."""
    if lookups is None:
        lookups = CharacterLookups.load([char])
    item = UserCharacter(
        character_id=char.character_id,
        character_name=char.character_name,
        is_primary=is_primary(char, primary),
        flags=[],
        is_dual_citizen=char.character_id in lookups.dual_citizen_ids,
    )
    try:
        if char.corporation_id is not None:
            item.corp_id = char.corporation_id
            item.corp_name = (
                lookups.corporation_names.get(char.corporation_id) or ""
            )
        if char.alliance_id is not None:
            item.alliance_id = char.alliance_id
            item.alliance_name = (
                lookups.alliance_names.get(char.alliance_id) or ""
            )
        if (
            item.is_primary
            and item.alliance_id not in FL33T_MEMBER_ALLIANCE_IDS
        ):
            if not user_has_pending_or_rejected_application(char.user):
                item.flags.append("MAIN_NOT_IN_FL33T")
        # Roles say what a character does with us, so this one needs none.
        if getattr(char, "tag_count", 0) == 0 and not item.is_dual_citizen:
            item.flags.append("NO_TAGS")
        level = char.esi_token_level or (
            scope_group(char.token) if char.token else None
        )
        if not level:
            item.flags.append("NO_TOKEN_LEVEL")
        if level:
            item.esi_token = token_type_str(level)
            # A token deleted outside the refresh path leaves no flag;
            # either way the pilot has to log in again.
            if char.esi_suspended or char.token_id is None:
                item.token_status = "SUSPENDED"
                item.flags.append("ESI_SUSPENDED")
            else:
                item.token_status = "ACTIVE"
                if outdated_scope_labels(
                    char,
                    lookups.token_scopes.get(char.token_id, set()),
                    lookups.rollouts,
                ):
                    item.flags.append("SCOPES_OUTDATED")
    except Exception as e:
        logger.error(
            "Error enriching character %s, %s", char.character_name, e
        )
        item.flags.append("DATA_ERROR")
    return item


# --- Add character (SSO) callback helpers ---


def set_or_remove_session_value(request, key, value):
    if value:
        request.session[key] = value
    else:
        request.session.pop(key, None)


def redirect_with_params(url: str, **params: str) -> str:
    """Add query params without dropping a query or fragment already on the url."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.update(params)
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            urlencode(query),
            parts.fragment,
        )
    )


def check_add_character_session_match(request, token):
    if "add_character_id" not in request.session:
        return None
    if str(token.character_id) == request.session["add_character_id"]:
        return None
    error_id = create_error_id()
    logger.warning(
        "Incorrect character in token refresh, %s != %s (%s)",
        str(token.character_id),
        request.session["add_character_id"],
        error_id,
    )
    return redirect(
        redirect_with_params(
            request.session["redirect_url"],
            error="wrong_character",
            error_id=error_id,
        )
    )


def _linked_token_level(token: Token, fallback_group: str) -> str:
    if token.scopes.exists():
        return scope_group(token) or fallback_group
    return fallback_group


def _delete_other_character_tokens(
    character_id: int, keep_token: Token
) -> None:
    Token.objects.filter(character_id=character_id).exclude(
        pk=keep_token.pk
    ).delete()


def apply_token_to_existing_character(
    character, token, token_type, user=None, extra_groups=()
) -> bool:
    """False when the login wasn't kept, because a dual citizen character
    stays on public scopes."""
    # pylint: disable-next=import-outside-toplevel
    from dual_citizens.helpers import stays_public

    owner = user if user is not None else token.user
    if (
        token_type != TokenType.PUBLIC
        and owner is not None
        and character.user_id == owner.pk
        and stays_public(character)
    ):
        # Logged in through "Add additional character": the dual citizen
        # character keeps its public login, and the wider one isn't kept.
        token.delete()
        return False
    group_name = token_type_str(token_type)

    new_scope_count = token.scopes.count()
    old_token = character.token
    level = _linked_token_level(token, group_name)
    # A login from another account is a transfer: the new SSO proves
    # ownership, so it wins even when the old account's token held more
    # scopes (that token may be long dead).
    moves_owner = owner is not None and character.user_id != owner.pk
    # A legacy character can belong to an account through its token alone.
    old_owner = character.user or (old_token.user if old_token else None)
    # A transfer starts from what the new owner granted: the old account's
    # scope groups would show as missing ("Needs refresh") on the new one.
    merged_groups = merge_scope_groups(
        None if moves_owner else getattr(character, "esi_scope_groups", None),
        *scope_groups_granted(token, token_type, extra_groups),
    )
    keeps_new_token = (
        moves_owner
        or old_token is None
        or old_token == token
        or new_scope_count >= old_token.scopes.count()
    )
    if not keeps_new_token:
        # A narrower grant must not replace the token, and it must not be
        # recorded as if the pilot had added the scope group.
        logger.info(
            "Discarding narrower token for %s (%s scopes < %s)",
            token.character_id,
            new_scope_count,
            old_token.scopes.count(),
        )
        token.delete()
        return True

    character.esi_scope_groups = merged_groups
    character.esi_token_level = level
    character.esi_suspended = False
    replaced = old_token != token or moves_owner
    if replaced:
        logger.info("Replacing token for %s", token.character_id)
        character.token = token
        character.user = owner
    with transaction.atomic():
        character.save()
        if moves_owner:
            character_changed_owner(
                character,
                old_owner,
                owner,
                actor=owner,
                how="added with an EVE login",
            )
    _delete_other_character_tokens(character.character_id, token)
    if replaced and live_esi_allowed():
        # Same first fetch as a new character: whatever the new token
        # grants (wallet, orders, contracts) is read now, not on the next
        # schedule. Recruiters see an applicant's data straight away.
        character_sync.queue_full_sync(character)
    return True


def maybe_populate_ceo_corporation(character, token_type):
    if token_type not in (
        TokenType.DIRECTOR,
        TokenType.MARKET,
        TokenType.EXECUTOR,
    ):
        return
    if not character.corporation_id:
        return
    corp = EveCorporation.objects.filter(
        corporation_id=character.corporation_id
    ).first()
    if corp:
        corp.populate()


def handle_add_character_esi_callback(
    request, token, token_type, dual_citizen=False
):
    """``dual_citizen``: the login is for the pilot's dual citizen character,
    which never becomes their main."""
    # pylint: disable-next=import-outside-toplevel
    from dual_citizens.login import (
        forget_dead_login,
        link_logged_in,
        refuse_login,
    )

    wrong_char_redirect = check_add_character_session_match(request, token)
    if wrong_char_redirect is not None:
        return wrong_char_redirect
    owner = owner_for_added_character(request, token)
    if dual_citizen:
        refusal = refuse_login(owner, token)
        if refusal:
            token.delete()
            return redirect(
                redirect_with_params(
                    request.session["redirect_url"], **refusal
                )
            )
    extra_groups = parse_scope_groups(
        ",".join(request.session.pop("add_scope_groups", None) or [])
    )
    if EveCharacter.objects.filter(character_id=token.character_id).exists():
        character = EveCharacter.objects.get(character_id=token.character_id)
        if dual_citizen:
            forget_dead_login(owner, character)
        kept = apply_token_to_existing_character(
            character, token, token_type, user=owner, extra_groups=extra_groups
        )
        if not kept:
            return redirect(
                redirect_with_params(
                    request.session["redirect_url"], dual_citizen="public"
                )
            )
    else:
        character = EveCharacter.objects.create(
            character_id=token.character_id,
            character_name=token.character_name,
            esi_token_level=token_type_str(token_type),
            esi_scope_groups=scope_groups_granted(
                token, token_type, extra_groups
            ),
            token=token,
            user=owner,
        )
        AuditEntry.objects.create(
            user=request.user,
            character=character,
            category="character_added",
            summary=f"User {request.user.username} added character {character.character_name}",
        )
    EveCharacterLog.objects.create(
        username=request.user.username,
        character_name=character.character_name,
    )
    if dual_citizen:
        outcome = link_logged_in(owner, character)
        return redirect(
            redirect_with_params(request.session["redirect_url"], **outcome)
        )
    if user_primary_character(request.user) is None:
        set_primary_character(request.user, character)
    maybe_populate_ceo_corporation(
        character,
        (
            TokenType.DIRECTOR
            if TokenType.DIRECTOR in extra_groups
            else token_type
        ),
    )
    return redirect(request.session["redirect_url"])
