"""Discord notification DM helpers (button payloads, custom ids)."""

NOTIF_ACK_CUSTOM_ID_PREFIX = "notif_ack:"
# "Was this helpful?" on types with ask_helpful; the bot opens the form.
NOTIF_HELPFUL_CUSTOM_ID_PREFIX = "notif_helpful:"
# Yes and No on types with ask_yes_no; the bot saves the answer.
NOTIF_YES_CUSTOM_ID_PREFIX = "notif_yes:"
NOTIF_NO_CUSTOM_ID_PREFIX = "notif_no:"
# Answer on types with ask_form; the bot opens the form.
NOTIF_FORM_CUSTOM_ID_PREFIX = "notif_form:"
BUTTON = 2
ACTION_ROW = 1
MAX_ROWS = 5
MAX_BUTTONS_PER_ROW = 5


def ack_custom_id(delivery_id: int) -> str:
    return f"{NOTIF_ACK_CUSTOM_ID_PREFIX}{int(delivery_id)}"


def mark_as_read_components(delivery_id: int) -> list[dict]:
    """Discord message components: one secondary button to ack/dismiss."""
    return [
        {
            "type": 1,  # ACTION_ROW
            "components": [
                {
                    "type": 2,  # BUTTON
                    "style": 2,  # Secondary
                    "label": "Mark as read",
                    "custom_id": ack_custom_id(delivery_id),
                }
            ],
        }
    ]


def link_button_components(label: str, url: str) -> list[dict]:
    """One link button. Replaces Mark as read when set on the payload."""
    return [
        {
            "type": 1,  # ACTION_ROW
            "components": [
                {
                    "type": 2,  # BUTTON
                    "style": 5,  # Link
                    "label": label,
                    "url": url,
                }
            ],
        }
    ]


def with_link_button(components: list[dict], label: str, url: str) -> list:
    """The components with a link button (e.g. "Open Dreads") first in the
    first row of buttons, so the pilot can open what the DM is about and
    still mark it as read. Unchanged when that row is full."""
    rows = [
        dict(row, components=list(row.get("components") or []))
        for row in components
    ]
    link = {"type": BUTTON, "style": 5, "label": label, "url": url}
    for row in rows:
        items = row["components"]
        if all(item.get("type") == BUTTON for item in items):
            if len(items) < MAX_BUTTONS_PER_ROW:
                items.insert(0, link)
            return rows
    return rows


def helpful_custom_id(delivery_id: int) -> str:
    return f"{NOTIF_HELPFUL_CUSTOM_ID_PREFIX}{int(delivery_id)}"


def helpful_button(delivery_id: int) -> dict:
    return {
        "type": BUTTON,
        "style": 1,  # Primary
        "label": "Was this helpful?",
        "custom_id": helpful_custom_id(delivery_id),
    }


def with_helpful_button(components: list[dict], delivery_id: int) -> list:
    """The components with "Was this helpful?" added: in the last row of
    buttons with room, else a new row. A row holding a select takes no
    button. Unchanged when there's no room at all."""
    rows = [
        dict(row, components=list(row.get("components") or []))
        for row in components
    ]
    button = helpful_button(delivery_id)
    for row in reversed(rows):
        items = row["components"]
        if items and all(item.get("type") == BUTTON for item in items):
            if len(items) < MAX_BUTTONS_PER_ROW:
                items.append(button)
                return rows
            break
    if len(rows) < MAX_ROWS:
        rows.append({"type": ACTION_ROW, "components": [button]})
    return rows


def yes_custom_id(delivery_id: int) -> str:
    return f"{NOTIF_YES_CUSTOM_ID_PREFIX}{int(delivery_id)}"


def no_custom_id(delivery_id: int) -> str:
    return f"{NOTIF_NO_CUSTOM_ID_PREFIX}{int(delivery_id)}"


def yes_no_components(
    delivery_id: int, yes: str = "Yes", no: str = "No"
) -> list[dict]:
    """A Yes (green) and a No (red) button, for a DM that asks a question."""
    return [
        {
            "type": ACTION_ROW,
            "components": [
                {
                    "type": BUTTON,
                    "style": 3,  # Success
                    "label": yes,
                    "custom_id": yes_custom_id(delivery_id),
                },
                {
                    "type": BUTTON,
                    "style": 4,  # Danger
                    "label": no,
                    "custom_id": no_custom_id(delivery_id),
                },
            ],
        }
    ]


def form_custom_id(delivery_id: int) -> str:
    return f"{NOTIF_FORM_CUSTOM_ID_PREFIX}{int(delivery_id)}"


def form_components(delivery_id: int) -> list[dict]:
    """An Answer button, for a DM that carries a form."""
    return [
        {
            "type": ACTION_ROW,
            "components": [
                {
                    "type": BUTTON,
                    "style": 1,  # Primary
                    "label": "Answer",
                    "custom_id": form_custom_id(delivery_id),
                }
            ],
        }
    ]
