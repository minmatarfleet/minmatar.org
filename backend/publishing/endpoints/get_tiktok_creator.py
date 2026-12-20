"""GET "/tiktok/creator" - the TikTok account as it may post now, for the
approval form's direct-post choices. direct is false when clips go to the
drafts instead."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from publishing import credentials, tiktok
from publishing.crypto import EncryptionNotConfigured
from publishing.endpoints.common import denied_approve
from publishing.endpoints.schemas import TikTokCreatorOut

PATH = "/tiktok/creator"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: TikTokCreatorOut, 403: ErrorResponse},
    "auth": AuthBearer(),
    "summary": "The TikTok account's direct-post options",
}


def get_tiktok_creator(request):
    denied = denied_approve(request.user)
    if denied:
        return denied
    if not tiktok.direct_on():
        return 200, {"direct": False}
    try:
        creator = tiktok.creator_info()
    except (
        tiktok.TikTokError,
        credentials.NotLinked,
        EncryptionNotConfigured,
    ) as e:
        return 200, {"direct": True, "problem": str(e)}
    return 200, {
        "direct": True,
        "nickname": creator.get("creator_nickname") or "",
        "username": creator.get("creator_username") or "",
        "avatar_url": creator.get("creator_avatar_url") or "",
        "privacy_options": [
            str(o) for o in creator.get("privacy_level_options") or []
        ],
        "comment_disabled": bool(creator.get("comment_disabled")),
        "duet_disabled": bool(creator.get("duet_disabled")),
        "stitch_disabled": bool(creator.get("stitch_disabled")),
        "max_seconds": int(creator.get("max_video_post_duration_sec") or 0),
    }
