from datetime import datetime
from audit.helpers import record_change
from html import unescape
from typing import List
import re

from ninja import Router
from pydantic import BaseModel
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.core.paginator import Paginator

from app.errors import ErrorResponse
from authentication import AuthBearer, AuthLenient
from campaigns.helpers import resolve_attachable_campaign
from campaigns.models import CampaignStatus
from campaigns.services import disclosure

from eveonline.helpers.characters.identity import (
    primary_characters_for_users,
)

from .announce import announce_group_post
from .authors import author_fields_for_main, post_author_fields
from .models import EvePost, EveTag
from groups.helpers.feature_access import can_use_feature
from manage_hub.changes import added, saving
from tribes.helpers.permissions import user_can_manage_group
from tribes.helpers.publishing import (
    KIND_POST,
    can_publish,
    host_group_ref,
    post_visible_to,
    visible_group_ids,
)
from tribes.models import TribeGroup
from tribes.schemas import HostGroupRef, RestrictedResponse, restricted


def _tribe_group_ids(post: EvePost) -> List[int]:
    # .all() reuses prefetch_related("tribe_groups") on list endpoints.
    return [group.id for group in post.tribe_groups.all()]


def _pin_denied(
    user, tribe_group_ids: List[int] | None, pinned: set[int]
) -> tuple | None:
    """A post goes on a group's page only from someone who may post as that
    group (or when it is already there)."""
    if not tribe_group_ids:
        return None
    for group in TribeGroup.objects.filter(
        id__in=tribe_group_ids, is_active=True
    ).select_related("tribe"):
        if group.id not in pinned and not can_publish(user, group, KIND_POST):
            return 403, {"detail": f"You can't post to {group.name}."}
    return None


def _set_tribe_groups(
    post: EvePost, tribe_group_ids: List[int] | None
) -> None:
    if tribe_group_ids is None:
        return
    post.tribe_groups.set(
        TribeGroup.objects.filter(id__in=tribe_group_ids, is_active=True)
    )


def _host_fields(post: EvePost) -> dict:
    return {
        "host_group": (
            host_group_ref(post.host_group) if post.host_group_id else None
        ),
        "members_only": bool(post.members_only),
    }


def _managed_group_ids(user) -> frozenset[int]:
    """Groups whose posts this user may edit as a manager."""
    return frozenset(
        group.pk
        for group in TribeGroup.objects.filter(
            pk__in=visible_group_ids(user)
        ).select_related("tribe")
        if user_can_manage_group(user, group)
    )


def _visible_posts_q(user) -> Q:
    """Published posts for everyone; a draft or trashed post only for its
    author and its group's managers. Members-only group posts only for the
    group, its managers and the author (docs/tribes/tribe-publishing.md)."""
    published = Q(state="published")
    q = Q(members_only=False)
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return q & published
    if user.is_superuser:
        return Q()
    group_ids = visible_group_ids(user)
    if group_ids:
        q |= Q(host_group_id__in=group_ids)
    visible = (q & published) | Q(user_id=user.pk)
    managed = _managed_group_ids(user) if group_ids else frozenset()
    if managed:
        visible |= Q(host_group_id__in=managed)
    return visible


def _may_see_unpublished(user, post: EvePost) -> bool:
    """A draft or trashed post: its author, a superuser, or a manager of the
    group it is posted as."""
    if not getattr(user, "is_authenticated", False) or not user.pk:
        return False
    if user.is_superuser or post.user_id == user.pk:
        return True
    return bool(post.host_group_id) and user_can_manage_group(
        user, post.host_group
    )


def _resolve_post_host(user, host_group_id: int):
    """The group to post as, or a Ninja error tuple."""
    group = (
        TribeGroup.objects.filter(pk=host_group_id, is_active=True)
        .select_related("tribe")
        .first()
    )
    if group is None:
        return 400, {"detail": f"No tribe group with id {host_group_id}"}
    if not can_publish(user, group, KIND_POST):
        return 403, {"detail": f"You can't post as {group.name}."}
    return group


def _may_edit_group_post(user, post: EvePost) -> bool:
    """A group post's author, or anyone who can manage its group."""
    if post.user_id == user.id:
        return True
    return user_can_manage_group(user, post.host_group)


def _shows_campaign(user, campaign) -> bool:
    """The campaign's slug is for those who may open it: not an undisclosed
    campaign's to anyone outside it, not a draft's to anyone but staff and
    its coordinators."""
    viewer = user if getattr(user, "is_authenticated", False) else None
    if not disclosure.sees_details(viewer, campaign):
        return False
    if campaign.status != CampaignStatus.DRAFT:
        return True
    return viewer is not None and (
        viewer.is_staff
        or viewer.is_superuser
        or campaign.pk in disclosure.coordinated_ids(viewer)
    )


def _campaign_fields(post: EvePost, user=None) -> dict:
    campaign = post.campaign if post.campaign_id else None
    if campaign is not None and not _shows_campaign(user, campaign):
        campaign = None
    return {
        "campaign_id": campaign.pk if campaign else None,
        "campaign_slug": campaign.slug if campaign else None,
    }


def _assign_campaign(post: EvePost, campaign_id: int | None, user):
    resolved = resolve_attachable_campaign(campaign_id, user)
    if isinstance(resolved, tuple):
        return resolved
    post.campaign = resolved
    return None


def _update_denied(user, post: EvePost | None) -> tuple | None:
    """Why the user may not update this post, or None."""
    if post and post.host_group_id:
        # A group post: its author or the group's managers.
        if not _may_edit_group_post(user, post):
            return 403, {"detail": "You can only update your own posts."}
        return None
    if not can_use_feature(user, "posts.edit"):
        return 403, {"detail": "You do not have permission to update a post."}
    if not post:
        return 404, {"detail": "Post not found."}
    if post.user_id != user.id:
        return 403, {"detail": "You can only update your own posts."}
    return None


def _may_publish_to_alliance(user, post: EvePost) -> bool:
    """Whether the user may take a group's post and publish it as an
    alliance post: what creating one takes, on a post of their own."""
    return can_use_feature(user, "posts.create") and (
        user.is_superuser or post.user_id == user.id
    )


def _apply_post_host(user, post: EvePost, payload) -> tuple | None:
    """Apply host_group_id / members_only from an update; None or error."""
    fields = payload.model_fields_set
    if "host_group_id" in fields and payload.host_group_id != (
        post.host_group_id
    ):
        if payload.host_group_id:
            group = _resolve_post_host(user, payload.host_group_id)
            if isinstance(group, tuple):
                return group
            post.host_group = group
        elif not _may_publish_to_alliance(user, post):
            return 403, {
                "detail": "Only the author, with the right to post to the alliance, can move this out of the group."
            }
        else:
            post.host_group = None
    opens_up = post.members_only and payload.members_only is False
    if (
        opens_up
        and post.host_group_id
        and not (user.is_superuser or post.user_id == user.id)
    ):
        return 403, {
            "detail": "Only the author can show a members-only post to everyone."
        }
    if "members_only" in fields and payload.members_only is not None:
        post.members_only = payload.members_only
    if post.host_group_id is None:
        post.members_only = False
    elif not post.host_group.allow_alliance_posts:
        post.members_only = True
    return None


def extract_first_image_link(content: str) -> str:
    """
    Extract the first image link from markdown content.

    Looks for patterns like ![image](https://example.com/image.png) and returns the URL.
    Returns an empty string if no image link is found.
    """
    # Pattern to match markdown image syntax: ![alt text](url)
    pattern = r"!\[.*?\]\((https?://[^\s)]+)\)"
    match = re.search(pattern, content)

    if match:
        return unescape(match.group(1))

    bare = re.search(
        r"(https://(?:preview\.redd\.it|external-preview\.redd\.it|"
        r"i\.redd\.it|i\.imgur\.com)/[^\s)]+)",
        content,
    )
    if bare:
        return unescape(bare.group(1))
    return ""


# The largest page of posts a caller can ask for.
MAX_PAGE_SIZE = 100

router = Router(tags=["Posts"])


class EvePostListResponse(BaseModel):
    post_id: int
    state: str
    title: str
    seo_description: str
    slug: str
    image: str  # Changed from 'content' to 'image'
    # The picture's size in pixels; null until posts.tasks has read it.
    image_width: int | None = None
    image_height: int | None = None
    date_posted: datetime
    user_id: int
    author_character_id: int
    author_character_name: str
    tag_ids: List[int]
    tribe_group_ids: List[int] = []
    host_group: HostGroupRef | None = None
    members_only: bool = False


class EvePostResponse(BaseModel):
    post_id: int
    state: str
    title: str
    seo_description: str
    slug: str
    content: str
    date_posted: datetime
    user_id: int
    author_character_id: int
    author_character_name: str
    tag_ids: List[int]
    tribe_group_ids: List[int] = []
    campaign_id: int | None = None
    campaign_slug: str | None = None
    host_group: HostGroupRef | None = None
    members_only: bool = False


class EveTagResponse(BaseModel):
    tag_id: int
    tag: str


class EveTagRequest(BaseModel):
    tag: str


class EveTagMergeRequest(BaseModel):
    into_tag_id: int


class EveTagCountResponse(BaseModel):
    tag_id: int
    tag: str
    post_count: int


class EveTagMergePreview(BaseModel):
    tag_id: int
    tag: str
    into_tag_id: int
    into_tag: str
    # Posts carrying the merged tag; all of them end up under `into_tag`.
    moving: int
    # Posts under `into_tag` after the merge (a post with both counts once).
    into_total: int


class CreateEvePostRequest(BaseModel):
    title: str
    state: str
    seo_description: str
    content: str
    tag_ids: List[int]
    tribe_group_ids: List[int] = []
    campaign_id: int | None = None
    # Post as a tribe group (needs the group's post right).
    host_group_id: int | None = None
    members_only: bool = False
    # Announce in the group's channel when the post is published (once).
    announce: bool = False


class UpdateEvePostRequest(BaseModel):
    title: str | None = None
    state: str | None = None
    seo_description: str | None = None
    content: str | None = None
    tag_ids: List[int] | None = None
    tribe_group_ids: List[int] | None = None
    campaign_id: int | None = None
    # Left out: unchanged. host_group_id null makes it an alliance post.
    host_group_id: int | None = None
    members_only: bool | None = None
    announce: bool | None = None


@router.get("/posts", response=List[EvePostListResponse], auth=AuthLenient())
def get_posts(
    request: HttpRequest,
    response: HttpResponse,
    user_id: int = None,
    tag_id: int = None,
    tribe_group_id: int = None,
    campaign_id: int = None,
    status: str = None,
    page_size: int = 20,
    page_num: int = None,
):
    posts = (
        EvePost.objects.all()
        .order_by("-date_posted")
        .select_related(
            "user",
            "user__eveplayer",
            "user__eveplayer__primary_character",
            "host_group__tribe",
        )
        .prefetch_related("tags", "tribe_groups")
        .filter(_visible_posts_q(request.user))
    )

    if user_id:
        posts = posts.filter(user_id=user_id)

    if tag_id:
        posts = posts.filter(tags__id=tag_id)

    if tribe_group_id:
        # Hosted by the group, or tagged with it ("Also show on groups").
        posts = posts.filter(
            Q(tribe_groups__id=tribe_group_id)
            | Q(host_group_id=tribe_group_id)
        ).distinct()

    if campaign_id:
        posts = posts.filter(campaign_id=campaign_id)

    if status:
        posts = posts.filter(state=status)

    if page_num:
        page_size = max(1, min(page_size, MAX_PAGE_SIZE))
        paginator = Paginator(posts, per_page=page_size)
        posts = paginator.get_page(page_num)
        response["x-total-count"] = EvePost.objects.filter(
            _visible_posts_q(request.user)
        ).count()

    posts = list(posts)
    mains = primary_characters_for_users(post.user_id for post in posts)
    response = []
    for post in posts:
        # Extract the first image link from the content
        image_link = extract_first_image_link(post.content)
        author_character_id, author_character_name = author_fields_for_main(
            mains.get(post.user_id)
        )

        measured = bool(image_link) and post.cover_url == image_link

        response.append(
            EvePostListResponse(
                post_id=post.id,
                state=post.state,
                seo_description=post.seo_description,
                title=post.title,
                slug=post.slug,
                image=image_link,  # Use the extracted image link with the new field name 'image'
                image_width=post.cover_width if measured else None,
                image_height=post.cover_height if measured else None,
                date_posted=post.date_posted,
                user_id=post.user.id,
                author_character_id=author_character_id,
                author_character_name=author_character_name,
                tag_ids=[tag.id for tag in post.tags.all()],
                tribe_group_ids=_tribe_group_ids(post),
                **_host_fields(post),
            )
        )
    return response


@router.get(
    "/posts/{post_id}",
    response={
        200: EvePostResponse,
        403: RestrictedResponse,
        404: ErrorResponse,
    },
    auth=AuthLenient(),
)
def get_post(request, post_id: int):
    post = (
        EvePost.objects.filter(id=post_id)
        .select_related(
            "user",
            "user__eveplayer",
            "user__eveplayer__primary_character",
            "campaign",
            "host_group__tribe",
        )
        .prefetch_related("tags", "tribe_groups")
        .first()
    )
    if post is None:
        return 404, {"detail": "Post not found"}
    if post.state != "published" and not _may_see_unpublished(
        request.user, post
    ):
        return 404, {"detail": "Post not found"}
    if not post_visible_to(request.user, post):
        return restricted(host_group_ref(post.host_group))

    author_character_id, author_character_name = post_author_fields(post.user)

    return EvePostResponse(
        post_id=post.id,
        state=post.state,
        seo_description=post.seo_description,
        title=post.title,
        slug=post.slug,
        content=post.content,
        date_posted=post.date_posted,
        user_id=post.user.id,
        author_character_id=author_character_id,
        author_character_name=author_character_name,
        tag_ids=[tag.id for tag in post.tags.all()],
        tribe_group_ids=_tribe_group_ids(post),
        **_campaign_fields(post, request.user),
        **_host_fields(post),
    )


@router.post(
    "/posts",
    response={403: ErrorResponse, 400: ErrorResponse, 200: EvePostResponse},
    auth=AuthBearer(),
)
def create_post(request, payload: CreateEvePostRequest):
    host_group = None
    if payload.host_group_id:
        # A group post needs the group's post right instead of posts.create.
        host_group = _resolve_post_host(request.user, payload.host_group_id)
        if isinstance(host_group, tuple):
            return host_group
    elif not can_use_feature(request.user, "posts.create"):
        return 403, {"detail": "You do not have permission to create a post."}

    denied = _pin_denied(request.user, payload.tribe_group_ids, set())
    if denied:
        return denied

    if EvePost.objects.filter(title=payload.title).exists():
        return 400, {"detail": "A post with this title already exists."}

    campaign = resolve_attachable_campaign(payload.campaign_id, request.user)
    if isinstance(campaign, tuple):
        return campaign

    post = EvePost.objects.create(
        title=payload.title,
        state=payload.state,
        seo_description=payload.seo_description,
        slug=EvePost.generate_slug(payload.title),
        content=payload.content,
        user=request.user,
        campaign=campaign,
        host_group=host_group,
        members_only=bool(
            host_group
            and (payload.members_only or not host_group.allow_alliance_posts)
        ),
    )
    post.tags.set(EveTag.objects.filter(id__in=payload.tag_ids))
    _set_tribe_groups(post, payload.tribe_group_ids)
    if payload.announce:
        announce_group_post(post)
    author_character_id, author_character_name = post_author_fields(post.user)

    return EvePostResponse(
        post_id=post.id,
        title=post.title,
        slug=post.slug,
        content=post.content,
        date_posted=post.date_posted,
        user_id=post.user.id,
        state=post.state,
        seo_description=post.seo_description,
        author_character_id=author_character_id,
        author_character_name=author_character_name,
        tag_ids=[tag.id for tag in post.tags.all()],
        tribe_group_ids=_tribe_group_ids(post),
        **_campaign_fields(post, request.user),
        **_host_fields(post),
    )


@router.patch(
    "/posts/{post_id}",
    response={
        403: ErrorResponse,
        400: ErrorResponse,
        200: EvePostResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
)
def update_post(request, post_id: int, payload: UpdateEvePostRequest):
    post = (
        EvePost.objects.filter(id=post_id)
        .select_related("host_group__tribe")
        .first()
    )
    error = _update_denied(request.user, post) or _apply_post_host(
        request.user, post, payload
    )
    if not error and payload.tribe_group_ids is not None:
        error = _pin_denied(
            request.user,
            payload.tribe_group_ids,
            set(post.tribe_groups.values_list("id", flat=True)),
        )
    if not error and "campaign_id" in payload.model_fields_set:
        error = _assign_campaign(post, payload.campaign_id, request.user)
    # Every check comes before the first write.
    if error:
        return error

    if payload.title:
        post.title = payload.title
        post.slug = EvePost.generate_slug(payload.title)

    if payload.state:
        post.state = payload.state

    if payload.seo_description:
        post.seo_description = payload.seo_description

    if payload.content:
        post.content = payload.content

    if payload.tag_ids:
        post.tags.set(EveTag.objects.filter(id__in=payload.tag_ids))

    if payload.tribe_group_ids is not None:
        _set_tribe_groups(post, payload.tribe_group_ids)

    post.save()
    if payload.announce:
        announce_group_post(post)
    author_character_id, author_character_name = post_author_fields(post.user)

    return EvePostResponse(
        post_id=post.id,
        title=post.title,
        slug=post.slug,
        content=post.content,
        date_posted=post.date_posted,
        user_id=post.user.id,
        state=post.state,
        seo_description=post.seo_description,
        author_character_id=author_character_id,
        author_character_name=author_character_name,
        tag_ids=[tag.id for tag in post.tags.all()],
        tribe_group_ids=_tribe_group_ids(post),
        **_campaign_fields(post, request.user),
        **_host_fields(post),
    )


@router.delete(
    "/posts/{post_id}",
    response={403: ErrorResponse, 404: ErrorResponse, 204: None},
    auth=AuthBearer(),
)
def delete_post(request, post_id: int):
    post = EvePost.objects.filter(id=post_id).first()
    if post and post.host_group_id:
        # A group post: its author or the group's managers.
        if not _may_edit_group_post(request.user, post):
            return 403, {"detail": "You can only delete your own posts."}
        post.delete()
        return 204, None

    if not can_use_feature(request.user, "posts.delete"):
        return 403, {"detail": "You do not have permission to delete a post."}
    if not post:
        return 404, {"detail": "Post not found."}
    if post.user_id != request.user.id:
        return 403, {"detail": "You can only delete your own posts."}

    post.delete()
    return 204, None


@router.get("/tags", response=List[EveTagResponse])
def get_tags(request):
    tags = EveTag.objects.all()
    response = []
    for tag in tags:
        response.append(
            EveTagResponse(
                tag_id=tag.id,
                tag=tag.tag,
            )
        )
    return response


TAGS_FEATURE = "posts.tags.manage"
TAGS_FORBIDDEN = "You do not have permission to manage tags."


def _clean_tag(name: str) -> str:
    return " ".join((name or "").split())


def tag_name_error(name: str, exclude_id: int | None = None):
    if not name:
        return "Enter a tag name."
    if len(name) > 100:
        return "Tags are at most 100 characters."
    clash = EveTag.objects.filter(tag__iexact=name)
    if exclude_id:
        clash = clash.exclude(id=exclude_id)
    if clash.exists():
        return "A tag with that name already exists."
    return None


def _tag_response(tag: EveTag) -> EveTagResponse:
    return EveTagResponse(tag_id=tag.id, tag=tag.tag)


@router.get(
    "/tags/counts",
    response={200: List[EveTagCountResponse], 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Post tags with how many posts carry each, most used first",
)
def get_tag_counts(request):
    if not can_use_feature(request.user, TAGS_FEATURE):
        return 403, {"detail": TAGS_FORBIDDEN}
    tags = EveTag.objects.annotate(post_count=Count("evepost")).order_by(
        "-post_count", "tag"
    )
    return [
        EveTagCountResponse(tag_id=t.id, tag=t.tag, post_count=t.post_count)
        for t in tags
    ]


@router.get(
    "/tags/{tag_id}/merge-preview",
    response={
        200: EveTagMergePreview,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="What merging a tag into another would do, in post counts",
)
def preview_tag_merge(request, tag_id: int, into_tag_id: int):
    if not can_use_feature(request.user, TAGS_FEATURE):
        return 403, {"detail": TAGS_FORBIDDEN}
    if into_tag_id == tag_id:
        return 400, {"detail": "Pick a different tag to merge into."}
    source = EveTag.objects.filter(id=tag_id).first()
    target = EveTag.objects.filter(id=into_tag_id).first()
    if source is None or target is None:
        return 404, {"detail": "Tag not found."}
    into_total = (
        EvePost.objects.filter(Q(tags=source) | Q(tags=target))
        .distinct()
        .count()
    )
    return EveTagMergePreview(
        tag_id=source.id,
        tag=source.tag,
        into_tag_id=target.id,
        into_tag=target.tag,
        moving=EvePost.objects.filter(tags=source).count(),
        into_total=into_total,
    )


@router.post(
    "/tags",
    response={200: EveTagResponse, 400: ErrorResponse, 403: ErrorResponse},
    auth=AuthBearer(),
    summary="Create a post tag",
)
def create_tag(request, payload: EveTagRequest):
    if not can_use_feature(request.user, TAGS_FEATURE):
        return 403, {"detail": TAGS_FORBIDDEN}
    name = _clean_tag(payload.tag)
    error = tag_name_error(name)
    if error:
        return 400, {"detail": error}
    with transaction.atomic():
        tag = EveTag.objects.create(tag=name)
        added(request.user, tag)
    return _tag_response(tag)


@router.patch(
    "/tags/{tag_id}",
    response={
        200: EveTagResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Rename a post tag",
)
def rename_tag(request, tag_id: int, payload: EveTagRequest):
    if not can_use_feature(request.user, TAGS_FEATURE):
        return 403, {"detail": TAGS_FORBIDDEN}
    tag = EveTag.objects.filter(id=tag_id).first()
    if tag is None:
        return 404, {"detail": "Tag not found."}
    name = _clean_tag(payload.tag)
    error = tag_name_error(name, exclude_id=tag.id)
    if error:
        return 400, {"detail": error}
    tag.tag = name
    with saving(request.user, tag):
        tag.save(update_fields=["tag"])
    return _tag_response(tag)


@router.post(
    "/tags/{tag_id}/merge",
    response={
        200: EveTagResponse,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
    auth=AuthBearer(),
    summary="Merge a tag into another: its posts move over and it is deleted",
)
def merge_tag(request, tag_id: int, payload: EveTagMergeRequest):
    if not can_use_feature(request.user, TAGS_FEATURE):
        return 403, {"detail": TAGS_FORBIDDEN}
    if payload.into_tag_id == tag_id:
        return 400, {"detail": "Pick a different tag to merge into."}
    source = EveTag.objects.filter(id=tag_id).first()
    target = EveTag.objects.filter(id=payload.into_tag_id).first()
    if source is None or target is None:
        return 404, {"detail": "Tag not found."}
    with transaction.atomic():
        for post in EvePost.objects.filter(tags=source):
            post.tags.add(target)
        record_change(
            request.user,
            f"Post tags: merged {source.tag} into {target.tag}",
            screen="post_tags",
        )
        source.delete()
    return _tag_response(target)
