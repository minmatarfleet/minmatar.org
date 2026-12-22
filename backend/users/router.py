import json
import logging

from typing import List, Optional
import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect
from ninja import Router
from pydantic import BaseModel
from ratelimit import RateLimitException

from app.dev_switches import fake_login_user_id
from app.errors import ErrorResponse, create_error_id
from authentication import AuthBearer, AuthLenient, signed_out
from discord.client import DiscordClient, DiscordError, discord_authorize_url
from discord.exceptions import DiscordRoleAssignmentError

# from discord.models import DiscordUser
from discord.core import make_nickname
from discord.helpers import get_expected_nickname
from discord.models import DiscordUser
from discord.tasks import sync_discord_user, sync_discord_nickname
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.models import EveCharacter
from esi.views import sso_redirect

from audit.models import AuditEntry

# from eveonline.models import EvePlayer
from groups.tasks import sync_user_corporation_groups, update_affiliation
from timezones.discord_roles import apply_roles as apply_timezone_roles
from users import deletion
from users.endpoints import router as endpoints_router
from users.eve_sso import EVE_LOGIN_SCOPES
from users.jwt_auth import (
    decode_user_jwt,
    issue_discord_user_jwt,
    issue_fake_login_jwt,
)
from users.oauth_state import begin_state, consume_state, valid_client_state
from users.redirects import (
    default_login_redirect_url,
    oauth_redirect,
    safe_login_redirect_url,
)

from .helpers import (
    parse_profile_ids,
    profile_for_viewer,
    get_user_profile,
    get_user_profiles,
    make_user_objects,
    offboard_user,
)
from .models import UserDesktopSettings
from .schemas import (
    AccountDeleteSchema,
    DesktopSettingsPatchSchema,
    DesktopSettingsSchema,
    DiscordNicknameOptionSchema,
    DiscordNicknamePatchSchema,
    DiscordNicknameSchema,
    UserProfileSchema,
)

logger = logging.getLogger(__name__)
LOGIN_STATE_FLOW = "site_login"
LOGIN_STATE_ERROR = "LOGIN_STATE"
CLIENT_STATE_SESSION_KEY = "authentication_client_state"
router = Router(tags=["Authentication"])
router.add_router("", endpoints_router)
discord = DiscordClient()

MOBILE_LOGIN_REDIRECT = "mobile://auth/callback"


@router.get(
    "/login",
    summary="Login with discord",
    description="This is URL that will redirect to Discord and generate a token, redirecting back to the URL specified in the redirect_url query parameter. An optional state (16-128 letters, digits, - or _) is sent back unchanged next to the token.",  # pylint: disable=line-too-long
)
def login(request, redirect_url: str, state: Optional[str] = None):
    if fake_login_user_id():
        return fake_login(request, redirect_url, state)

    redirect_url = safe_login_redirect_url(
        redirect_url, default_login_redirect_url()
    )
    logger.debug(f"Adding redirect URL to session: {redirect_url}")
    request.session["authentication_redirect_url"] = redirect_url
    client_state = valid_client_state(state)
    if client_state:
        request.session[CLIENT_STATE_SESSION_KEY] = client_state
    else:
        request.session.pop(CLIENT_STATE_SESSION_KEY, None)
    return redirect(
        discord_authorize_url(
            settings.DISCORD_CLIENT_ID,
            settings.DISCORD_REDIRECT_URL,
            state=begin_state(request, LOGIN_STATE_FLOW),
        )
    )


@router.get("/callback", include_in_schema=False)
def callback(
    request,
    code: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
    state: Optional[str] = None,
):
    redirect_url = redirect_url_from_session(request)
    client_state = request.session.pop(CLIENT_STATE_SESSION_KEY, None)

    # Note that while `code` is marked optional, the endpoint will not work without it
    if code is None:
        error_id = create_error_id()
        if error == "access_denied":
            logger.info(
                "Discord login denied by user: %s, %s (%s)",
                error,
                error_description,
                error_id,
            )
        else:
            logger.error(
                "No code returned in Discord redirect: %s, %s (%s)",
                error,
                error_description,
                error_id,
            )
        return redirect(f"{redirect_url}?error=DENIED&id={error_id}")

    if not consume_state(request, LOGIN_STATE_FLOW, state):
        error_id = create_error_id()
        logger.warning("Discord login refused: state mismatch (%s)", error_id)
        return redirect(
            f"{redirect_url}?error={LOGIN_STATE_ERROR}&id={error_id}"
        )

    logger.debug("Recived discord callback with code: ...%s", code[-5:])

    try:
        user = discord.complete_oauth_login(
            code, settings.DISCORD_REDIRECT_URL
        )
    except DiscordError as e:
        logger.log(
            e.log_level,
            "Discord OAuth login failed (%s): %d %s",
            e.id,
            e.status_code,
            e.description,
        )
        return redirect(f"{redirect_url}?error={e.code}&id={e.id}")

    logger.debug("Discord OAuth login succeeded for: %s", user["username"])

    django_user = make_user_objects(user)

    encoded_jwt_token = issue_discord_user_jwt(request, django_user, user)
    logger.debug("Signed JWT Token: ...%s", encoded_jwt_token[-5:])

    logger.info("Login success: %s -> %s", django_user.username, redirect_url)
    redirect_url = redirect_url + "?token=" + encoded_jwt_token
    if client_state:
        redirect_url += "&state=" + client_state
    return redirect(redirect_url)


class SessionSchema(BaseModel):
    character_id: int
    character_name: str
    avatar: Optional[str] = None
    user_id: Optional[int] = None
    username: Optional[str] = None
    is_superuser: bool = False


@router.get(
    "/login/eve",
    summary="Login with EVE Online SSO",
    description=(
        "Redirects to EVE Online SSO using the shared /sso/callback URL. "
        "After authorization, redirects back to redirect_url with ?token= "
        "containing a JWT with at least character_id (and user_id when linked)."
    ),
)
def login_eve(request, redirect_url: str):
    if fake_login_user_id():
        return fake_login(request, redirect_url)

    redirect_url = safe_login_redirect_url(redirect_url, MOBILE_LOGIN_REDIRECT)
    if not settings.ESI_SSO_CLIENT_ID or not settings.ESI_SSO_CALLBACK_URL:
        error_id = create_error_id()
        logger.error("EVE login not configured (%s)", error_id)
        return oauth_redirect(
            f"{redirect_url}?error=NOT_CONFIGURED&id={error_id}"
        )

    request.session["authentication_redirect_url"] = redirect_url

    return sso_redirect(
        request,
        scopes=EVE_LOGIN_SCOPES,
        return_to="eve_mobile_sso_complete",
    )


@router.get(
    "/session",
    summary="Resolve a mobile session JWT",
    description=(
        "Decodes the JWT issued after EVE SSO login. Works for character-only "
        "sessions and fully linked accounts."
    ),
    response={200: SessionSchema, 401: ErrorResponse},
)
def get_session(request):
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return 401, ErrorResponse(detail="Missing bearer token.")

    token = authorization.removeprefix("Bearer ").strip()
    try:
        payload = decode_user_jwt(token)
    except Exception:
        return 401, ErrorResponse(detail="Invalid token.")

    character_id = payload.get("character_id")
    if not character_id:
        return 401, ErrorResponse(detail="Token missing character_id.")

    user_id = payload.get("user_id")
    if user_id:
        # Logout everywhere ends this session too (authentication.signed_out).
        user = (
            User.objects.select_related("sign_out").filter(id=user_id).first()
        )
        if user is not None and signed_out(user, payload):
            return 401, ErrorResponse(detail="Signed out.")

    return SessionSchema(
        character_id=int(character_id),
        character_name=str(payload.get("character_name", "")),
        avatar=payload.get("avatar"),
        user_id=payload.get("user_id"),
        username=payload.get("username"),
        is_superuser=bool(payload.get("is_superuser", False)),
    )


@router.get(
    "/me",
    summary="Get the authenticated user profile",
    auth=AuthBearer(),
    response={200: UserProfileSchema},
)
def get_current_user(request):
    return get_user_profile(request.user.id)


DESKTOP_SETTINGS_MAX_KEYS = 100
DESKTOP_SETTINGS_MAX_KEY_LENGTH = 64
DESKTOP_SETTINGS_MAX_BYTES = 32_000


def desktop_settings_response(row):
    if row is None:
        return DesktopSettingsSchema(values={}, updated_at=None)
    return DesktopSettingsSchema(values=row.values, updated_at=row.updated_at)


@router.get(
    "/me/desktop-settings",
    summary="Get the desktop app settings saved on your account",
    auth=AuthBearer(),
    response={200: DesktopSettingsSchema},
)
def get_desktop_settings(request):
    row = UserDesktopSettings.objects.filter(user=request.user).first()
    return desktop_settings_response(row)


@router.patch(
    "/me/desktop-settings",
    summary="Merge changes into the desktop app settings on your account",
    description=(
        "Sets each key in values; a null value removes the key. Keys not "
        "sent are left alone, so two PCs changing different settings don't "
        "overwrite each other."
    ),
    auth=AuthBearer(),
    response={200: DesktopSettingsSchema, 400: ErrorResponse},
)
def patch_desktop_settings(request, payload: DesktopSettingsPatchSchema):
    for key in payload.values:
        if not key or len(key) > DESKTOP_SETTINGS_MAX_KEY_LENGTH:
            return 400, ErrorResponse(detail=f"Invalid setting key: {key!r}")

    with transaction.atomic():
        row, _ = UserDesktopSettings.objects.select_for_update().get_or_create(
            user=request.user
        )
        values = dict(row.values or {})
        for key, value in payload.values.items():
            if value is None:
                values.pop(key, None)
            else:
                values[key] = value
        if len(values) > DESKTOP_SETTINGS_MAX_KEYS:
            return 400, ErrorResponse(detail="Too many settings.")
        if len(json.dumps(values)) > DESKTOP_SETTINGS_MAX_BYTES:
            return 400, ErrorResponse(detail="Settings are too large.")
        row.values = values
        row.save()
    return desktop_settings_response(row)


def discord_nickname_response(user):
    discord_user = DiscordUser.objects.filter(user_id=user.id).first()
    if discord_user is None:
        return DiscordNicknameSchema()
    characters = EveCharacter.objects.filter(owned_by_q(user.id)).order_by(
        "character_name"
    )
    options = [
        DiscordNicknameOptionSchema(
            character_id=character.character_id,
            character_name=character.character_name,
            nickname=make_nickname(character, discord_user),
        )
        for character in characters
    ]
    chosen = discord_user.nickname_character
    chosen_id = None
    if chosen is not None and any(
        option.character_id == chosen.character_id for option in options
    ):
        chosen_id = chosen.character_id
    return DiscordNicknameSchema(
        character_id=chosen_id,
        current=get_expected_nickname(user),
        options=options,
    )


@router.get(
    "/me/discord-nickname",
    summary="Get which of your characters is shown as your Discord nickname",
    auth=AuthBearer(),
    response={200: DiscordNicknameSchema},
)
def get_discord_nickname(request):
    return discord_nickname_response(request.user)


@router.patch(
    "/me/discord-nickname",
    summary="Choose which of your characters is shown as your Discord nickname",
    description=(
        "Any character you own. The corporation ticker still follows the "
        "chosen character's corporation. A null character_id goes back to "
        "your main."
    ),
    auth=AuthBearer(),
    response={
        200: DiscordNicknameSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def patch_discord_nickname(request, payload: DiscordNicknamePatchSchema):
    discord_user = DiscordUser.objects.filter(user_id=request.user.id).first()
    if discord_user is None:
        return 404, ErrorResponse(detail="Discord account not linked.")
    character = None
    if payload.character_id is not None:
        character = EveCharacter.objects.filter(
            owned_by_q(request.user.id), character_id=payload.character_id
        ).first()
        if character is None:
            return 403, ErrorResponse(
                detail="You can only use a character you own."
            )
    discord_user.nickname_character = character
    discord_user.save(update_fields=["nickname_character", "updated_at"])
    sync_discord_nickname(request.user, True)
    return discord_nickname_response(request.user)


def redirect_url_from_session(request):
    default = default_login_redirect_url()
    redirect_url = request.session.get("authentication_redirect_url")
    if not redirect_url:
        logger.warning("No redirect URL found in session")
    return safe_login_redirect_url(redirect_url, default)


@router.get(
    "/{user_id}/profile",
    summary="Get user by ID",
    description="This will return the user's information based on the ID of the user.",
    response={
        200: UserProfileSchema,
        404: ErrorResponse,
    },
    auth=AuthLenient(),
)
def get_user_by_id(request, user_id: int):
    if not User.objects.filter(id=user_id).exists():
        return 404, ErrorResponse(detail="User not found.")
    return profile_for_viewer(request, get_user_profile(user_id))


@router.get(
    "",
    summary="Search for user profiles",
    description="This will search for users based on the query provided.",
    response={
        200: UserProfileSchema,
        404: ErrorResponse,
    },
    auth=AuthLenient(),
)
def query_users(request, username: str):
    user = User.objects.filter(username=username).first()
    if user is None:
        return 404, ErrorResponse(detail="User not found.")
    return profile_for_viewer(request, get_user_profile(user.id))


@router.get(
    "/profiles",
    summary="Search for user profiles",
    description="This will search for users based on the query provided.",
    response={
        200: List[UserProfileSchema],
        404: ErrorResponse,
    },
    auth=AuthLenient(),
)
def query_multiple_users(
    request, username: str = "", ids: str = ""
) -> List[UserProfileSchema]:
    if username:
        user = User.objects.filter(username=username).first()
        if user is None:
            return 404, ErrorResponse(detail="User not found.")
        return [profile_for_viewer(request, get_user_profile(user.id))]

    if ids:
        user_ids = parse_profile_ids(ids)
        return [
            profile_for_viewer(request, profile)
            for profile in get_user_profiles(user_ids)
        ]

    return []


@router.delete(
    "/delete",
    summary="Delete account",
    description=(
        "Deletes the user account, its ESI tokens and Discord link at once; "
        "characters are unlinked and SRP requests are kept. This "
        "action is irreversible. `confirm_name` must be the main character's "
        "name (case-insensitive), as GET /me/deletion gives it."
    ),
    auth=AuthBearer(),
    response={200: str, 400: ErrorResponse},
)
def delete_account(request, payload: AccountDeleteSchema):
    if not deletion.confirmation_matches(request.user, payload.confirm_name):
        return 400, ErrorResponse(
            detail="Type the confirmation shown to delete the account."
        )
    AuditEntry.objects.create(
        category="user_deleted",
        summary=f"User self-deleted: {request.user.username}",
    )
    request.user.delete()
    request.session.flush()
    return "Account deleted successfully"


@router.post(
    "/{user_id}/sync",
    summary="Sync user with Discord",
    description="This will sync the user with Discord. You can only sync your own account.",
    auth=AuthBearer(),
    response={
        200: str,
        403: ErrorResponse,
        404: ErrorResponse,
        410: ErrorResponse,
        502: ErrorResponse,
    },
)
def sync_user(request, user_id: int):
    if request.user.id != user_id:
        return 403, ErrorResponse(detail="You can only sync your own account.")
    try:
        update_affiliation(user_id)
        sync_user_corporation_groups(request.user)
        apply_timezone_roles([user_id])
        sync_discord_user(user_id)
    except DiscordRoleAssignmentError as e:
        # Offboard inside affiliation's atomic block rolls back; redo outside.
        if "member not on Discord server" not in str(e):
            raise
        if User.objects.filter(id=user_id).exists():
            offboard_user(user_id)
        return 410, ErrorResponse(
            detail=(
                "Account was offboarded because the Discord member "
                "was not found on the server."
            )
        )
    except User.DoesNotExist:
        return 404, ErrorResponse(detail="User not found.")
    except DISCORD_UNAVAILABLE as e:
        return _discord_unavailable(user_id, e)
    # sync_discord_user may offboard the account when Discord returns Unknown Member
    if not User.objects.filter(id=user_id).exists():
        return 410, ErrorResponse(
            detail=(
                "Account was offboarded because the Discord member "
                "was not found on the server."
            )
        )
    try:
        sync_discord_nickname(request.user, True)
    except DISCORD_UNAVAILABLE as e:
        return _discord_unavailable(user_id, e)
    return "User synced successfully"


# A Discord 5xx, a 429 that outlasted the retries, or a timeout: the pilot
# can try again shortly, so it isn't a server error (#3453).
DISCORD_UNAVAILABLE = (requests.RequestException, RateLimitException)


def _discord_unavailable(user_id: int, error: Exception):
    logger.warning("Discord sync for user %s failed: %s", user_id, error)
    return 502, ErrorResponse(
        detail="Discord didn't answer, try again in a minute."
    )


def fake_login(request, redirect_url, state=None):
    """Fake user login for local dev server only."""

    user_id = int(fake_login_user_id())
    logger.warning("*** FAKE USER LOGIN (id=%d) ***", user_id)

    django_user = User.objects.get(id=user_id)
    encoded_jwt_token = issue_fake_login_jwt(request, django_user)
    logger.debug("Signed JWT Token: ...%s", encoded_jwt_token[-5:])

    redirect_url = safe_login_redirect_url(
        redirect_url, default_login_redirect_url()
    )
    logger.info("Redirecting to authentication URL... %s", redirect_url)
    redirect_url = redirect_url + "?token=" + encoded_jwt_token
    client_state = valid_client_state(state)
    if client_state:
        redirect_url += "&state=" + client_state
    return redirect(redirect_url)
