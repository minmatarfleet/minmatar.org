"""What the endpoints and MCP tools show of a submission."""

from __future__ import annotations

from publishing import service, storage
from publishing.models import (
    Submission,
    SubmissionKind,
    SubmissionStatus,
)


def submitter_name(submission: Submission) -> str:
    if submission.submitter_id:
        return submission.submitter.username
    if submission.agent_key_id:
        return f"Agent: {submission.agent_key.name}"
    return ""


def public_link(submission: Submission) -> str:
    post = getattr(submission, "youtube_post", None)
    if submission.kind == SubmissionKind.VIDEO:
        return post.url if post and post.status == "public" else ""
    if submission.kind == SubmissionKind.CLIP:
        tt = getattr(submission, "tiktok_post", None)
        return tt.posted_url if tt else ""
    ig = getattr(submission, "instagram_post", None)
    return ig.permalink if ig else ""


def summary(submission: Submission) -> dict:
    try:
        link = public_link(submission)
    except Submission.DoesNotExist:  # pragma: no cover - defensive
        link = ""
    return {
        "id": submission.pk,
        "kind": submission.kind,
        "source": submission.source,
        "status": submission.status,
        "status_label": SubmissionStatus(submission.status).label,
        "title": submission.title,
        "summary": submission.summary,
        "caption": submission.caption,
        "chapters": submission.chapters,
        "credit_name": submission.credit_name,
        "original_link": submission.original_link,
        "music": submission.music,
        "music_source": submission.music_source,
        "ai_generated": submission.ai_generated,
        "fit_line": submission.fit_line,
        "spec_problems": list(submission.spec_problems or []),
        "is_short": submission.is_short,
        "size_bytes": submission.size_bytes,
        "decision_note": submission.decision_note,
        "created_at": submission.created_at,
        "submitter": submitter_name(submission),
        "link": link,
    }


def review_out(review) -> dict | None:
    if review is None:
        return None
    if review.agent_key_id:
        by = f"Agent: {review.agent_key.name}"
    elif review.reviewer_id:
        by = review.reviewer.username
    else:
        by = ""
    return {
        "recommendation": review.recommendation,
        "checklist": review.checklist or {},
        "notes": review.notes,
        "title": review.title,
        "description": review.description,
        "tags": list(review.tags or []),
        "caption": review.caption,
        "by": by,
        "created_at": review.created_at,
    }


def _signed(bucket, key: str) -> str:
    return bucket.presign_get(key) if key and bucket else ""


def with_media(submission: Submission, bucket=None, settings_row=None) -> dict:
    """The approval page's view: signed 10-minute links to the media."""
    if bucket is None and storage.configured():
        bucket = storage.storage()
    out = summary(submission)
    live = submission.files_deleted_at is None
    out["thumbnail_url"] = (
        _signed(bucket, submission.thumbnail_key) if live else ""
    )
    out["frame_sheet_url"] = (
        _signed(bucket, submission.frame_sheet_key) if live else ""
    )
    out["video_url"] = _signed(bucket, submission.object_key) if live else ""
    out["images"] = [
        {
            "position": image.position,
            "width": image.width,
            "height": image.height,
            "rendered_width": image.rendered_width,
            "rendered_height": image.rendered_height,
            "alt_text": image.alt_text,
            "url": _signed(bucket, image.rendered_key) if live else "",
        }
        for image in submission.images.all()
    ]
    review = service.latest_review(submission)
    out["review"] = review_out(review)
    copy = service.draft_copy(submission, settings_row, review)
    out["draft_title"] = copy["title"]
    out["draft_description"] = copy["description"]
    out["draft_tags"] = copy["tags"]
    out["draft_caption"] = copy["caption"]
    error = ""
    percent = 0
    yt = (
        getattr(submission, "youtube_post", None)
        if submission.kind == SubmissionKind.VIDEO
        else None
    )
    if yt is not None:
        error = yt.last_error
        if yt.total_bytes:
            percent = int(100 * yt.bytes_sent / yt.total_bytes)
    elif submission.kind in (SubmissionKind.SCREENSHOTS, SubmissionKind.REEL):
        ig = getattr(submission, "instagram_post", None)
        error = ig.last_error if ig else ""
    tt = (
        getattr(submission, "tiktok_post", None)
        if submission.kind == SubmissionKind.CLIP
        else None
    )
    out["post_caption"] = ""
    out["in_drafts_at"] = None
    if tt is not None:
        error = tt.last_error
        if tt.total_bytes:
            percent = int(100 * tt.bytes_sent / tt.total_bytes)
        out["post_caption"] = tt.caption
        out["in_drafts_at"] = tt.in_drafts_at
    out["publishing_error"] = error
    out["upload_percent"] = percent
    return out
