"""Forms on Discord notification deliveries.

Types registered with ask_form carry up to five questions in the payload's
`form`, each {"label", "description"}. The DM's Answer button makes the bot
load them from here, open a Discord pop-up, and save the answers.
"""

from __future__ import annotations

from django.contrib.auth.models import AbstractBaseUser

from notifications.ack import AckError, owned_delivery
from notifications.models import (
    NotificationDelivery,
    NotificationFormResponse,
)

# Discord's limits on a pop-up form.
MAX_QUESTIONS = 5
MAX_LABEL = 45
MAX_DESCRIPTION = 100
MAX_ANSWER = 1000


def form_questions(delivery: NotificationDelivery) -> list[dict]:
    """The delivery's questions; empty when it carries no form."""
    if not delivery.payload.get("ask_form"):
        return []
    return delivery.payload.get("form") or []


def form_response(
    delivery: NotificationDelivery,
) -> NotificationFormResponse | None:
    # Reads the reverse one-to-one, which caches the row on the delivery.
    return getattr(delivery, "form_response", None)


def form_answers(delivery: NotificationDelivery) -> list[dict]:
    """Each question with the saved answer ("" when not answered)."""
    response = form_response(delivery)
    answers = response.answers if response else []
    return [
        {
            "label": question["label"],
            "description": question.get("description") or "",
            "answer": answers[index] if index < len(answers) else "",
        }
        for index, question in enumerate(form_questions(delivery))
    ]


def owned_form(
    delivery_id: int, *, requester: AbstractBaseUser, discord_user_id: int
) -> NotificationDelivery:
    """The delivery, when it carries a form and is theirs (same rules as
    Mark as read). Raises AckError otherwise."""
    delivery = owned_delivery(
        delivery_id, requester=requester, discord_user_id=discord_user_id
    )
    if not form_questions(delivery):
        raise AckError("That message has no form", status_code=404)
    return delivery


def save_form(
    delivery_id: int,
    *,
    requester: AbstractBaseUser,
    discord_user_id: int,
    answers: list[str],
) -> NotificationDelivery:
    """Save the recipient's answers; answering again replaces them."""
    delivery = owned_form(
        delivery_id, requester=requester, discord_user_id=discord_user_id
    )
    if len(answers) != len(form_questions(delivery)):
        raise AckError("Send one answer per question")
    cleaned = [answer.strip() for answer in answers]
    if not any(cleaned):
        raise AckError("Answer at least one question")
    response, _ = NotificationFormResponse.objects.update_or_create(
        delivery=delivery,
        defaults={"user_id": delivery.user_id, "answers": cleaned},
    )
    delivery.form_response = response
    return delivery
