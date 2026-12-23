import hashlib
import json

from help_tickets.models import HelpRequestCategory


def _category_users(category: HelpRequestCategory) -> list:
    """Who answers a category: the tribe group's chiefs, then assignees."""
    users = []
    if category.tribe_group_id:
        # pylint: disable-next=import-outside-toplevel
        from tribes.helpers.chiefs import ChiefResolver

        # Every timezone chief, else whoever stands in for them.
        users += ChiefResolver().for_group(category.tribe_group).users
    users += category.assignees.all()
    return users


def category_user_ids(category: HelpRequestCategory) -> list[int]:
    return list(dict.fromkeys(user.id for user in _category_users(category)))


def category_discord_ids(category: HelpRequestCategory) -> list[int]:
    """The Discord accounts a ticket in this category mentions."""
    return list(
        dict.fromkeys(
            user.discord_user.id
            for user in _category_users(category)
            if getattr(user, "discord_user", None) is not None
        )
    )


def _section_label(category: HelpRequestCategory) -> str:
    if category.section:
        return category.section
    if category.tribe_group_id:
        return category.tribe_group.tribe.name
    return "General"


def build_help_ticket_panel_config() -> dict:
    categories = []
    queryset = (
        HelpRequestCategory.objects.filter(is_active=True)
        .select_related("tribe_group__tribe")
        .prefetch_related(
            "assignees__discord_user",
            "tribe_group__chief_seats__user__discord_user",
        )
        .order_by("sort_order", "title")
    )
    for category in queryset:
        categories.append(
            {
                "id": category.id,
                "code": category.code,
                "title": category.title,
                "description": category.description,
                "section": _section_label(category),
                "mention_discord_ids": category_discord_ids(category),
            }
        )

    payload = {
        "embed_title": "Need help?",
        "embed_description": (
            "Choose a team below. "
            "For alliance or general topics, use the panel above.\n\n"
            "**NOTE:** This is an experimental feature, we are migrating away from "
            "our previous ticket bot. Please use this and report any issues in #public."
        ),
        "categories": categories,
    }
    payload["hash"] = compute_panel_content_hash(payload)
    return payload


def compute_panel_content_hash(config: dict) -> str:
    hash_input = {
        "embed_title": config["embed_title"],
        "embed_description": config["embed_description"],
        "categories": config["categories"],
    }
    serialized = json.dumps(hash_input, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
