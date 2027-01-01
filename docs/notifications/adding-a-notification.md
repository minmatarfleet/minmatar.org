# Adding a notification type

## 1. Register the type

In `backend/notifications/types/` (or import from an app and register in `NotificationsConfig.ready`):

```python
from notifications.models import NotificationChannel
from notifications.registry import NotificationType, register

MY_TYPE = register(
    NotificationType(
        key="feature.event",
        feature="feature",
        label="Human label",
        description="Shown in preferences UI",
        channels=(
            NotificationChannel.WEB,
            NotificationChannel.DISCORD,
            NotificationChannel.EVE_MAIL,
        ),
        defaults={
            NotificationChannel.WEB: True,
            NotificationChannel.DISCORD: False,
            NotificationChannel.EVE_MAIL: False,
        },
        render=render_fn,  # context dict → payload dict
        supports_topic_subscription=False,  # True for broadcast audiences
        ask_helpful=False,  # True: a "Was this helpful?" button on Discord DMs
        ask_yes_no=False,  # True: the DM is a question with Yes / No buttons
        ask_form=False,  # True: an Answer button opens the payload's `form`
        needs_feature="",  # A pilot feature: others don't see the type in their preferences
    )
)
```

`ask_helpful=True` adds the **Was this helpful?** button to the type's Discord DMs; answers land in
`NotificationFeedback` (see the README). Use it when you want to learn whether a DM is worth sending.
`ask_yes_no=True` makes the DM a question instead: Yes and No buttons replace Mark as read, and the answer is the
delivery's `NotificationFeedback` row (`helpful` is yes or no). `yes_no_labels=("I'll light it", "Not this time")` names the
buttons, and `on_answer` runs on every answer and returns what to tell the pilot (it must stand being called twice).
`ask_form=True` asks up to five written questions, which `render` returns as `form`; answers land in
`NotificationFormResponse`.

`render` should return keys used by channels: `title`, `body`, `url` (web), `discord_message`, `subject`, `eve_mail_body`.

Discord DMs are wrapped as embeds with an **author** from the type's `feature`
(e.g. `industry` → `Industry`). Register a label/color in
`notifications.discord_format` when you add a new feature key.

**Copy:** write for busy humans. Short title, one plain sentence of what happened, one clear next step. Avoid jargon ("ESI", "assignment", "coordinator") in user-facing text.

## 2. Pick a mechanism

| Pattern | When | How |
|---------|------|-----|
| **Broadcast** | Many recipients | Build audience (`users_participated_in_orders_since` ∪ `topic_subscribers`) → `notify_users(...)` |
| **Action-ack** | Notify the actor after they do something | `notify_user(request.user, ...)` with next-step context |
| **External-event** | ESI/sync detects something | Match domain object → `notify_user` with stable `idempotency_key` |

Audience helpers live in `notifications.audiences`; domain participation queries stay in the feature app.

An EVE mail to someone with no account here: [eve-mail.md](eve-mail.md).

## 3. Emit after successful writes

Call emit helpers **after** DB commit / success path. Catch and log exceptions so notifications never fail the primary action.

Use `idempotency_key` for anything that may re-run (Celery sync, retries). Keys are unique per `(idempotency_key, channel)`; fan-out automatically suffixes `:u{user_id}`.

## 4. Channel prerequisites

Deliveries are **skipped** (not failed) when:

- Web: no `UserSubscription` or missing VAPID config
- Discord: no linked `DiscordUser`
- Eve mail: no primary character

## 5. Preferences UI

Registered types appear under `/api/notifications/preferences` automatically. Broadcast types with `supports_topic_subscription=True` also get topic subscribe/unsubscribe endpoints.
