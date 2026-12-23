"""Direct messages and the corporation CEO lookup for the Discord MCP.

`send_direct_message` reaches only members who linked Discord on the site,
for a key with `can_send_dms`, within the write limits and
`AgentDiscordSettings.dms_per_day`. The message goes out through the
notification framework (`notify_user`), so the bot's DM pacing, retries,
the delivery row and the recipient's notification settings all apply, and
the Celery worker sends it a few seconds after the call. Every DM ends with
a line naming who the assistant sent it for.

`kind: permission_request` asks the message as a question, with Yes and No
buttons; `get_dm_answer` reads the recipient's answer (and the Was this
helpful? answer on a recruitment lead), only for DMs the same key sent, so
an agent never needs to read anyone's DMs.

`kind: feedback_form` adds an Answer button that opens up to five written
questions in a Discord pop-up; `get_dm_answer` reads those answers too.

`find_corporation_ceo` reads the site's corporations (FL33T and BUILD) and
says whether the CEO has linked Discord. It never calls ESI.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from discord.models import DiscordUser
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.corporations.permissions import ceo_user
from notifications.forms import (
    MAX_DESCRIPTION,
    MAX_LABEL,
    MAX_QUESTIONS,
    form_answers,
)
from notifications.models import (
    NotificationChannel,
    NotificationDelivery,
    NotificationFeedback,
    NotificationFormResponse,
    NotificationPreference,
)
from notifications.service import notify_user
from notifications.types.agent import (
    DIRECT_MESSAGE_KEY,
    FEEDBACK_FORM_KEY,
    PERMISSION_REQUEST_KEY,
    RECRUITMENT_LEAD_KEY,
)

from .discord_api import snowflake
from .tools import Context, Tool, ToolRefused, check_dm_write

MAX_TITLE = 256
MAX_CONTENT = 3500  # under Discord's 4096 for an embed, with the footer
MAX_DEDUPE_KEY = 500
MAX_MATCHES = 10
KINDS = {
    "message": DIRECT_MESSAGE_KEY,
    "recruitment_lead": RECRUITMENT_LEAD_KEY,
    "permission_request": PERMISSION_REQUEST_KEY,
    "feedback_form": FEEDBACK_FORM_KEY,
}
KIND_OF_TYPE = {type_key: kind for kind, type_key in KINDS.items()}
# What the recipient was asked, by kind; kinds not here ask nothing.
QUESTIONS = {
    "recruitment_lead": "Was this helpful?",
    "permission_request": "the message (Yes / No)",
    "feedback_form": "the form (see answers)",
}
DM_TOOL = "send_direct_message"


def check_dm_quota(ctx: Context) -> None:
    """DMs this key actually sent today: deliveries, so a repeat answered
    already_sent doesn't use the quota up."""
    sent = NotificationDelivery.objects.filter(
        notification_type__in=list(KINDS.values()),
        payload__agent_key_id=ctx.key.id,
        created_at__gte=timezone.now() - timedelta(days=1),
    ).count()
    if sent >= ctx.settings.dms_per_day:
        raise ToolRefused(
            f"Daily direct message limit reached ({ctx.settings.dms_per_day} "
            "per key)"
        )


def footer(ctx: Context) -> str:
    owner = ctx.key.created_by
    who = owner.username if owner else ctx.key.name
    return f"Sent by the alliance assistant for {who}"


def store_key(kind: str, dedupe_key) -> str | None:
    """The notify idempotency key: namespaced and bounded."""
    if dedupe_key in (None, ""):
        return None
    if not isinstance(dedupe_key, str) or len(dedupe_key) > MAX_DEDUPE_KEY:
        raise ToolRefused(
            f"dedupe_key must be text up to {MAX_DEDUPE_KEY} characters"
        )
    digest = hashlib.sha256(dedupe_key.strip().encode("utf-8")).hexdigest()
    return f"agent_dm:{kind}:{digest[:32]}"


def _text(args: dict, name: str, limit: int, required: bool) -> str:
    value = args.get(name)
    if value in (None, ""):
        if required:
            raise ToolRefused(f"{name} is required")
        return ""
    if not isinstance(value, str):
        raise ToolRefused(f"{name} must be text")
    value = value.strip()
    if required and not value:
        raise ToolRefused(f"{name} is required")
    if len(value) > limit:
        raise ToolRefused(f"{name} is over {limit} characters")
    return value


def form_of(kind: str, questions) -> list[dict]:
    """The form's questions, checked against Discord's pop-up limits."""
    if kind != "feedback_form":
        if questions:
            raise ToolRefused("questions go with kind feedback_form only")
        return []
    if not isinstance(questions, list) or not (
        1 <= len(questions) <= MAX_QUESTIONS
    ):
        raise ToolRefused(f"questions must be a list of 1 to {MAX_QUESTIONS}")
    form = []
    for question in questions:
        if not isinstance(question, dict):
            raise ToolRefused("Each question is an object with a label")
        form.append(
            {
                "label": _text(question, "label", MAX_LABEL, required=True),
                "description": _text(
                    question, "description", MAX_DESCRIPTION, required=False
                ),
            }
        )
    return form


def send_direct_message(ctx: Context, args: dict) -> dict:
    kind = args.get("kind") or "message"
    if kind not in KINDS:
        raise ToolRefused(f"kind must be one of {', '.join(KINDS)}")
    type_key = KINDS[kind]
    user_id = snowflake(args.get("user_id"), "user_id")
    content = _text(args, "content", MAX_CONTENT, required=True)
    title = _text(args, "title", MAX_TITLE, required=False)
    form = form_of(kind, args.get("questions"))
    idempotency = store_key(kind, args.get("dedupe_key"))

    check_dm_write(ctx)
    recipient = (
        DiscordUser.objects.select_related("user").filter(id=user_id).first()
    )
    if recipient is None or recipient.user is None:
        raise ToolRefused(
            "That Discord user hasn't linked Discord on my.minmatar.org, so "
            "the assistant can't message them"
        )
    user = recipient.user
    result = {"recipient": user.username, "discord_user_id": str(user_id)}

    if idempotency:
        earlier = NotificationDelivery.objects.filter(
            idempotency_key=f"{idempotency}:u{user.id}",
            channel=NotificationChannel.DISCORD,
        ).first()
        if earlier:
            return {
                **result,
                "status": "already_sent",
                "delivery_id": earlier.id,
                "delivery_status": earlier.status,
            }
    check_dm_quota(ctx)
    turned_off = NotificationPreference.objects.filter(
        user=user,
        notification_type=type_key,
        channel=NotificationChannel.DISCORD,
        enabled=False,
    ).exists()
    if turned_off:
        raise ToolRefused(
            f"{user.username} turned these messages off in their "
            "notification settings"
        )

    deliveries = notify_user(
        user,
        type_key,
        {
            "title": title,
            "content": content,
            "footer": footer(ctx),
            "agent_key_id": ctx.key.id,
            "form": form,
        },
        idempotency_key=idempotency,
    )
    if not deliveries:
        raise ToolRefused("Nothing was sent; it may already have been sent")
    return {
        **result,
        "status": "pending",
        "delivery_id": deliveries[0].id,
        "note": (
            "The notifications worker sends it within seconds. If their "
            "DMs are closed, the delivery is marked skipped."
        ),
    }


def _delivery_id(value) -> int:
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ToolRefused(
            "delivery_id is required: the number send_direct_message returned"
        )
    return value


def _form_answer(delivery: NotificationDelivery) -> dict:
    response = NotificationFormResponse.objects.filter(
        delivery=delivery
    ).first()
    return {
        "answered": response is not None,
        "answers": [
            {"question": row["label"], "answer": row["answer"]}
            for row in form_answers(delivery)
        ],
        "answered_at": response.updated_at.isoformat() if response else None,
    }


def get_dm_answer(ctx: Context, args: dict) -> dict:
    """The recipient's Yes / No, or form answers, on a DM this key sent."""
    delivery_id = _delivery_id(args.get("delivery_id"))
    delivery = (
        NotificationDelivery.objects.select_related("user")
        .filter(
            id=delivery_id,
            notification_type__in=list(KINDS.values()),
            payload__agent_key_id=ctx.key.id,
        )
        .first()
    )
    if delivery is None:
        raise ToolRefused(
            "No direct message with that delivery_id was sent with this key"
        )
    kind = KIND_OF_TYPE[delivery.notification_type]
    result = {
        "delivery_id": delivery.id,
        "kind": kind,
        "recipient": delivery.user.username,
        "delivery_status": delivery.status,
        "sent_at": delivery.sent_at.isoformat() if delivery.sent_at else None,
        "question": QUESTIONS.get(kind),
        "answered": False,
        "answer": None,
    }
    if kind not in QUESTIONS:
        return {
            **result,
            "note": (
                "This kind asks nothing; send kind permission_request for "
                "a Yes / No answer"
            ),
        }
    if kind == "feedback_form":
        return {**result, **_form_answer(delivery)}
    feedback = NotificationFeedback.objects.filter(delivery=delivery).first()
    if feedback is None:
        return result
    return {
        **result,
        "answered": True,
        "answer": "yes" if feedback.helpful else "no",
        "comment": feedback.comment,
        "answered_at": feedback.updated_at.isoformat(),
    }


def _corporation_row(corporation) -> dict:
    ceo = corporation.ceo
    user = ceo_user(corporation)
    discord = (
        DiscordUser.objects.filter(user_id=user.id).first() if user else None
    )
    return {
        "corporation_id": corporation.corporation_id,
        "name": corporation.name,
        "ticker": corporation.ticker,
        "ceo_character_id": ceo.character_id if ceo else None,
        "ceo_character_name": ceo.character_name if ceo else None,
        "linked": discord is not None,
        "discord_user_id": str(discord.id) if discord else None,
        "site_username": user.username if user else None,
    }


def find_corporation_ceo(ctx: Context, args: dict) -> dict:
    query = args.get("corporation")
    if isinstance(query, int):
        query = str(query)
    if not isinstance(query, str) or not query.strip():
        raise ToolRefused("corporation is required: a name, ticker or id")
    query = query.strip().strip("[]")
    corporations = member_corporations().select_related("ceo")
    match = Q(name__iexact=query) | Q(ticker__iexact=query)
    if query.isdigit():
        match |= Q(corporation_id=int(query))
    found = list(corporations.filter(match)[: MAX_MATCHES + 1])
    if not found:
        raise ToolRefused(
            "No FL33T or BUILD corporation has that name, ticker or id"
        )
    if len(found) > 1:
        names = ", ".join(
            f"{c.name} [{c.ticker}] ({c.corporation_id})"
            for c in found[:MAX_MATCHES]
        )
        raise ToolRefused(
            f"More than one corporation matches; pass its id: {names}"
        )
    return _corporation_row(found[0])


_ID = {"type": "string", "description": "A Discord id (snowflake)."}

DM_TOOLS = [
    Tool(
        "find_corporation_ceo",
        "The CEO of a FL33T or BUILD corporation, by name, ticker or id, and "
        "whether they linked Discord on the site (discord_user_id is what "
        "send_direct_message takes). Reads the site, not ESI.",
        {
            "corporation": {
                "type": "string",
                "description": "A corporation name, ticker or id.",
            },
        },
        ["corporation"],
        find_corporation_ceo,
    ),
    Tool(
        DM_TOOL,
        "Send a direct message as the bot to a member who linked Discord on "
        "the site. Only for keys with DM access; each call needs a person's "
        "approval. The message is an embed ending with a line naming who "
        "you sent it for. kind recruitment_lead adds a Was this helpful? "
        "button. kind permission_request asks the message as a yes or no "
        "question: write it so Yes and No answer it (e.g. 'May we post "
        "your clip on our YouTube, credited to you?'); the DM gets Yes and "
        "No buttons and get_dm_answer reads the answer. kind feedback_form "
        "asks up to five written questions (questions) in a Discord form "
        "behind an Answer button; get_dm_answer reads the answers. Pass dedupe_key (e.g. the thread URL) so the same thing is "
        "never sent to the same person twice: a repeat returns "
        "already_sent. Sent by the notifications worker within seconds.",
        {
            "user_id": _ID,
            "content": {
                "type": "string",
                "maxLength": MAX_CONTENT,
                "description": "Markdown; code blocks work.",
            },
            "title": {"type": "string", "maxLength": MAX_TITLE},
            "kind": {
                "type": "string",
                "enum": list(KINDS),
                "description": "Default message.",
            },
            "dedupe_key": {"type": "string", "maxLength": MAX_DEDUPE_KEY},
            "questions": {
                "type": "array",
                "minItems": 1,
                "maxItems": MAX_QUESTIONS,
                "description": (
                    "For kind feedback_form: what the form asks. Each can "
                    "be skipped."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string", "maxLength": MAX_LABEL},
                        "description": {
                            "type": "string",
                            "maxLength": MAX_DESCRIPTION,
                            "description": "A smaller line under the label.",
                        },
                    },
                    "required": ["label"],
                },
            },
        },
        ["user_id", "content"],
        send_direct_message,
        is_write=True,
    ),
    Tool(
        "get_dm_answer",
        "The recipient's answer to a direct message this key sent: Yes or "
        "No on a permission_request, Was this helpful? on a "
        "recruitment_lead, or answers (one per question, empty when "
        "skipped) on a feedback_form. answered is false until they click; they can "
        "change their answer, so read it again before acting on an old "
        "one. Reads the site; no one's DMs are read.",
        {
            "delivery_id": {
                "type": "integer",
                "description": "The delivery_id send_direct_message returned.",
            },
        },
        ["delivery_id"],
        get_dm_answer,
    ),
]
