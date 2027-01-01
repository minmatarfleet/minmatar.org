"""EVE mail: to any character, and the text of one.

``mail_character`` mails a character nobody on the site owns. Everyone else
gets ``notify_user``, whose preferences and channels include EVE mail. Both
send a registered notification type's ``eve_mail_body``, so a feature writes
its mail once. How to add one: docs/notifications/eve-mail.md.

The text helpers (``text``, ``link``, ``body``) escape what people typed:
the EVE client renders HTML in mail.
"""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable
from urllib.parse import urlencode

from django.db import transaction
from django.utils import timezone

from app.links import site_url
from notifications.models import (
    CharacterMail,
    CharacterMailStatus,
    NotificationChannel,
)
from notifications.registry import get_type

logger = logging.getLogger(__name__)

# The same mail isn't sent again sooner than this, whoever asks.
COOLDOWN = timedelta(hours=1)

REFUSED = (
    "EVE refused the mail: they charge for mail from people they don't know."
)
FAILED = "The EVE mail couldn't be sent. Try again later."


# The text ---------------------------------------------------------------


def text(value: str) -> str:
    """Words for a mail, escaped."""
    return html.escape(str(value), quote=False)


def link(url: str, label: str) -> str:
    return f'<a href="{html.escape(url)}">{html.escape(label)}</a>'


def body(paragraphs: Iterable[str]) -> str:
    """A mail from its paragraphs, each already through ``text`` or
    ``link``. Empty ones are left out. Signed by the alliance."""
    return "<br><br>".join(
        [*(p for p in paragraphs if p), "Fly safe,<br>Minmatar Fleet Alliance"]
    )


def sign_in_url(path: str) -> str:
    """A link for someone who has never used the site: Discord sign-in, then
    EVE's login to add their character, then ``path``."""
    add_character = "/redirects/add_character_init?" + urlencode(
        {"redirect": path}
    )
    return site_url(
        "/redirects/auth_init?" + urlencode({"redirect_url": add_character})
    )


# Sending ----------------------------------------------------------------


@dataclass(frozen=True)
class MailState:
    """What a page shows about one mail."""

    sending: bool = False
    mailed_at: datetime | None = None
    error: str | None = None


def recent(at: datetime | None) -> bool:
    return bool(at and at > timezone.now() - COOLDOWN)


def states(keys: Iterable[str]) -> dict[str, MailState]:
    """The mails sent under ``keys``; a key never mailed is left out."""
    return {
        mail.key: MailState(
            sending=mail.status == CharacterMailStatus.PENDING
            and recent(mail.queued_at),
            mailed_at=mail.sent_at,
            error=(
                mail.error
                if mail.status == CharacterMailStatus.FAILED
                else None
            ),
        )
        for mail in CharacterMail.objects.filter(key__in=list(keys))
    }


def was_mailed(key: str) -> bool:
    return CharacterMail.objects.filter(
        key=key, sent_at__isnull=False
    ).exists()


def _claim(character_id: int, type_key: str, context: dict, key: str, again):
    """The mail to queue, or None when it was sent or is on its way. One
    caller wins when two ask at once."""
    now = timezone.now()
    values = {
        "character_id": character_id,
        "notification_type": type_key,
        "context": context,
        "status": CharacterMailStatus.PENDING,
        "error": "",
        "queued_at": now,
    }
    mail, created = CharacterMail.objects.get_or_create(
        key=key, defaults=values
    )
    if created:
        return mail
    on_its_way = mail.status == CharacterMailStatus.PENDING and recent(
        mail.queued_at
    )
    if on_its_way or recent(mail.sent_at) or (mail.sent_at and not again):
        return None
    # Another caller that got here first has changed queued_at.
    claimed = CharacterMail.objects.filter(
        pk=mail.pk, queued_at=mail.queued_at
    ).update(**values)
    return mail if claimed else None


def mail_character(
    character_id: int,
    type_key: str,
    context: dict | None = None,
    *,
    key: str,
    again: bool = False,
) -> bool:
    """EVE mail a character nobody on the site owns, once the transaction
    commits. Returns whether a mail was queued.

    ``key`` names the mail: it goes out once however often this is called,
    or at most once an hour with ``again``. ``context`` is what the type's
    ``render`` gets, or what its ``mail_context`` turns into that as the
    mail is sent. It is stored: keep it to plain JSON.
    """
    if (
        NotificationChannel.EVE_MAIL
        not in get_type(type_key).allowed_channels()
    ):
        raise ValueError(f"{type_key} has no EVE mail channel")
    mail = _claim(character_id, type_key, context or {}, key, again)
    if mail is None:
        return False

    def enqueue() -> None:
        # pylint: disable-next=import-outside-toplevel
        from notifications.tasks import deliver_character_mail

        # Never breaks the action the mail is about.
        try:
            deliver_character_mail.delay(mail.pk)
        except Exception:  # pylint: disable=broad-except
            logger.warning("Could not queue EVE mail %s", key, exc_info=True)
            give_up(mail.pk, FAILED)

    transaction.on_commit(enqueue)
    return True


def _on_the_site(character_id: int) -> bool:
    # pylint: disable-next=import-outside-toplevel
    from eveonline.models import EveCharacter

    return EveCharacter.objects.filter(
        character_id=character_id, user__isnull=False
    ).exists()


def deliver(mail_id: int) -> str:
    """Send one queued mail. Raises ``ChannelSendError`` when it is worth
    trying again; any other failure is kept on the mail."""
    # pylint: disable-next=import-outside-toplevel
    from notifications.channels import (
        ChannelSendError,
        EveMailRefused,
        send_eve_mail_to_character,
    )

    mail = CharacterMail.objects.filter(pk=mail_id).first()
    if mail is None or mail.status != CharacterMailStatus.PENDING:
        return "nothing_to_send"
    ntype = get_type(mail.notification_type)
    context = mail.context
    if ntype.mail_context is not None:
        context = ntype.mail_context(mail.character_id, context)
    # No longer wanted, or signed in since: the feature tells them on the
    # site. Forgotten, so a later mail under this key can go out.
    if context is None or _on_the_site(mail.character_id):
        mail.delete()
        return "not_needed"
    payload = ntype.render(context)
    try:
        send_eve_mail_to_character(
            mail.character_id,
            payload.get("subject") or payload["title"],
            payload.get("eve_mail_body") or text(payload["body"]),
        )
    except EveMailRefused:
        give_up(mail_id, REFUSED)
        return "refused"
    except ChannelSendError as error:
        if error.retryable:
            raise
        logger.warning("EVE mail %s failed: %s", mail.key, error)
        give_up(mail_id, FAILED)
        return "failed"
    CharacterMail.objects.filter(pk=mail_id).update(
        status=CharacterMailStatus.SENT, sent_at=timezone.now(), error=""
    )
    return "sent"


def give_up(mail_id: int, reason: str) -> None:
    CharacterMail.objects.filter(pk=mail_id).update(
        status=CharacterMailStatus.FAILED, error=reason
    )
