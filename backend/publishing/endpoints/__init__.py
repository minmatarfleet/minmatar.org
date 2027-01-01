"""/api/publishing: member media for the alliance's YouTube, Instagram and
TikTok (docs/media/README.md)."""

from ninja import Router

from publishing.endpoints import (
    delete_credential,
    get_approvals,
    get_connect,
    get_footage_upload,
    get_instagram_callback,
    get_my_submissions,
    get_out,
    get_schedule,
    get_setup,
    get_status,
    get_stories,
    get_tiktok_callback,
    get_tiktok_creator,
    get_youtube_callback,
    post_approve,
    post_deny,
    post_discard,
    post_footage_finish,
    post_footage_links,
    post_make_public,
    post_posted,
    post_retry,
    post_setup_test,
    post_story_approve,
    post_story_move,
    post_story_pull_back,
    post_story_send_back,
    post_submission,
    post_uploaded,
    put_setup_discord,
)

router = Router(tags=["Publishing"])

for module in (
    get_status,
    post_submission,
    get_my_submissions,
    post_uploaded,
    get_approvals,
    post_approve,
    post_deny,
    get_stories,
    get_tiktok_creator,
    post_story_approve,
    post_story_send_back,
    get_schedule,
    post_story_move,
    post_story_pull_back,
    get_out,
    post_make_public,
    post_discard,
    post_posted,
    post_retry,
    get_setup,
    post_setup_test,
    put_setup_discord,
    delete_credential,
    get_connect,
    get_youtube_callback,
    get_instagram_callback,
    get_tiktok_callback,
    get_footage_upload,
    post_footage_links,
    post_footage_finish,
):
    handler = getattr(module, module.__name__.rsplit(".", 1)[1])
    getattr(router, module.METHOD)(module.PATH, **module.ROUTE_SPEC)(handler)
