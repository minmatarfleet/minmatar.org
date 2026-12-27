"""Admin › Changes: what a settings save changed, and taking it back.

A settings endpoint wraps its save::

    with saving(request.user, settings, "Buyback settings: ..."):
        settings.save()

and the site's audit log (``audit.AuditEntry``) gets one entry, in the same
transaction, with the old and new value of every field that moved. ``added``
and ``removed`` do the same for a row that comes or goes. ``SETTINGS``
(settings_list.py) says which models are settings, which fields count, and
what Undo may do.

A save that isn't in ``SETTINGS`` can still be listed, without Undo, by
passing ``screen`` to ``audit.helpers.record_change``.
"""

from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Q

from audit.helpers import record_change
from audit.models import AuditEntry
from manage_hub.settings_list import (
    CORPORATION,
    SETTINGS,
    TRIBE_GROUP,
    Setting,
)

Action = AuditEntry.Action

GONE = "That no longer exists."
MOVED = "It changed again since, so it stays."
UNDONE = "That was already put back."
KEPT = "This change can't be undone."
NOT_YOURS = "You can't change this setting."


class UndoRefused(Exception):
    """Why a change can't be put back, in words for the page."""


# --- Values -----------------------------------------------------------------


def key_of(obj: models.Model, kind: str = "") -> str:
    label = obj._meta.label
    return f"{label}#{kind}" if kind else label


def _model(key: str):
    return apps.get_model(key.split("#")[0])


def plain(value):
    """A value JSON can hold, the same for the same setting."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return value


def read_values(obj, setting: Setting, fields) -> dict:
    values = {}
    for name in fields:
        if name in setting.extras:
            values[name] = setting.extras[name].read(obj)
        else:
            field = obj._meta.get_field(name)
            values[name] = plain(getattr(obj, field.attname))
    return values


def _text(obj, setting: Setting, name: str) -> Optional[str]:
    """What a person calls the value, when the stored one is an id or a code."""
    if name in setting.extras:
        text = setting.extras[name].text
        return text(obj) if text else None
    field = obj._meta.get_field(name)
    if field.is_relation:
        related = getattr(obj, name)
        return str(related) if related is not None else None
    if field.choices:
        return str(getattr(obj, f"get_{name}_display")())
    return None


def _label(model, setting: Setting, name: str) -> str:
    if name in setting.labels:
        return setting.labels[name]
    return str(model._meta.get_field(name).verbose_name)


# pylint: disable=protected-access
def stored(obj, lock: bool = False):
    rows = type(obj)._base_manager.filter(pk=obj.pk)
    return (rows.select_for_update() if lock else rows).first()


def _snapshot(obj, setting: Setting) -> tuple[dict, dict]:
    if obj is None:
        return {}, {}
    return (
        read_values(obj, setting, setting.fields),
        {name: _text(obj, setting, name) for name in setting.fields},
    )


def _rows(model, setting: Setting, before, after) -> list[dict]:
    old, old_text = before
    new, new_text = after
    rows = []
    for name in setting.fields:
        if old.get(name) == new.get(name):
            continue
        rows.append(
            {
                "field": name,
                "label": _label(model, setting, name),
                "old": old.get(name),
                "new": new.get(name),
                "old_text": old_text.get(name),
                "new_text": new_text.get(name),
            }
        )
    return rows


# --- Writing ----------------------------------------------------------------


def _record(user, obj, summary, action, rows, *, kind, undoes) -> AuditEntry:
    key = key_of(obj, kind)
    setting = SETTINGS[key]
    title = setting.title(obj)[:255]
    return record_change(
        user,
        summary or f"{title}: {action}",
        screen=setting.screen,
        title=title,
        action=action,
        target_type=key,
        target_id=obj.pk,
        corporation_id=(
            setting.corporation_id(obj) if setting.corporation_id else None
        ),
        changes=rows,
        undoes=undoes,
    )


@contextmanager
def saving(user, obj, summary: str = "", *, kind: str = "", undoes=None):
    """Save a setting inside this block. It is a transaction, and it logs
    nothing when no listed field moved."""
    setting = SETTINGS[key_of(obj, kind)]
    with transaction.atomic():
        before = _snapshot(stored(obj, lock=True), setting)
        yield
        now = stored(obj)
        rows = _rows(type(obj), setting, before, _snapshot(now, setting))
        if rows:
            _record(
                user,
                now,
                summary,
                Action.CHANGED,
                rows,
                kind=kind,
                undoes=undoes,
            )
            if undoes and setting.after_undo:
                setting.after_undo(user, now, rows)


def added(
    user, obj, summary: str = "", *, kind: str = "", undoes=None
) -> AuditEntry:
    setting = SETTINGS[key_of(obj, kind)]
    rows = _rows(type(obj), setting, ({}, {}), _snapshot(stored(obj), setting))
    return _record(
        user, obj, summary, Action.ADDED, rows, kind=kind, undoes=undoes
    )


def removed(
    user, obj, summary: str = "", *, kind: str = "", undoes=None
) -> AuditEntry:
    """Call it before the delete, in the same transaction."""
    setting = SETTINGS[key_of(obj, kind)]
    rows = _rows(type(obj), setting, _snapshot(obj, setting), ({}, {}))
    return _record(
        user, obj, summary, Action.REMOVED, rows, kind=kind, undoes=undoes
    )


# --- Reading ----------------------------------------------------------------


def visible_changes(user):
    """The changes to what this person runs, newest first."""
    # The settings screens import this module, and these import theirs.
    # pylint: disable=import-outside-toplevel
    from manage_hub.screens import reachable_screens
    from users.endpoints.get_me_gates import led_corporations, led_tribe_groups

    entries = AuditEntry.objects.exclude(screen="").order_by("-id")
    if user.is_superuser:
        return entries
    for key, setting in SETTINGS.items():
        if setting.visible_rows:
            entries = entries.exclude(
                Q(target_type=key)
                & ~Q(target_id__in=setting.visible_rows(user).values("pk"))
            )
    return entries.filter(
        Q(screen__in=[screen.key for screen in reachable_screens(user)])
        | Q(
            screen=CORPORATION,
            corporation_id__in=[
                row.corporation_id for row in led_corporations(user.id)
            ],
        )
        | Q(
            screen=TRIBE_GROUP,
            tribe_group_id__in=[
                row.group_id for row in led_tribe_groups(user.id)
            ],
        )
    )


class SaveRights:
    """Which settings this person may save, asked the way the save endpoints
    ask. Seeing a change isn't enough to undo it. One object answers for a
    whole page of changes."""

    def __init__(self, user):
        self.user = user
        self._answers: dict = {}

    def allow(self, screen: str, corporation_id: Optional[int]) -> bool:
        if self.user.is_superuser:
            return True
        key = (screen, corporation_id)
        if key not in self._answers:
            self._answers[key] = self._ask(screen, corporation_id)
        return self._answers[key]

    def _ask(self, screen: str, corporation_id: Optional[int]) -> bool:
        # The settings screens import this module, and these import theirs.
        # pylint: disable=import-outside-toplevel
        from eveonline.helpers.corporations.permissions import (
            can_edit_corporation_settings,
        )
        from eveonline.models import EveCorporation
        from groups.helpers.feature_access import can_use_feature
        from manage_hub.screens import save_feature

        if screen != CORPORATION:
            feature = save_feature(screen)
            return bool(feature) and can_use_feature(self.user, feature)
        corporation = EveCorporation.objects.filter(
            corporation_id=corporation_id
        ).first()
        return corporation is not None and can_edit_corporation_settings(
            self.user, corporation
        )


def can_undo(
    user, entry: AuditEntry, rights: Optional[SaveRights] = None
) -> bool:
    """Whether to offer Undo. ``undo`` checks again, with the row locked."""
    return _undoable(user, entry) and (rights or SaveRights(user)).allow(
        entry.screen, entry.corporation_id
    )


def _undoable(user, entry: AuditEntry) -> bool:
    setting = SETTINGS.get(entry.target_type)
    if setting is None or entry.target_id is None or was_undone(entry):
        return False
    if entry.action == Action.ADDED and not setting.undo_added:
        return False
    if entry.action == Action.REMOVED and not setting.undo_removed:
        return False
    changed = {row["field"] for row in entry.changes}
    if changed & setting.kept_fields:
        return False
    return user.is_superuser or not changed & setting.superuser_fields


def was_undone(entry: AuditEntry) -> bool:
    return hasattr(entry, "undone_by")


# --- Undo -------------------------------------------------------------------


def undo(user, entry_id: int) -> AuditEntry:
    """Put back what an entry changed, and log that too.

    Raises AuditEntry.DoesNotExist for one the person can't see, and
    UndoRefused when it can't be put back, with nothing changed.
    """
    with transaction.atomic():
        visible_changes(user).get(pk=entry_id)
        entry = AuditEntry.objects.select_for_update().get(pk=entry_id)
        if was_undone(entry):
            raise UndoRefused(UNDONE)
        if not _undoable(user, entry):
            raise UndoRefused(KEPT)
        if not can_undo(user, entry):
            raise UndoRefused(NOT_YOURS)
        try:
            # Its own savepoint, so a refused write leaves the transaction
            # usable.
            with transaction.atomic():
                _put_back(user, entry)
        except models.ProtectedError as error:
            raise UndoRefused("Something else uses it now.") from error
        except IntegrityError as error:
            raise UndoRefused(MOVED) from error
        except ValidationError as error:
            raise UndoRefused("; ".join(error.messages)) from error
        result = AuditEntry.objects.filter(undoes=entry).first()
        if result is None:
            raise UndoRefused(MOVED)
        if entry.assistant_action:
            # manage_hub.assistant_safety builds on this module.
            # pylint: disable-next=import-outside-toplevel,cyclic-import
            from manage_hub.assistant_safety import stop_if_undone

            # robust: the undo is done, whatever comes of this.
            transaction.on_commit(
                lambda: stop_if_undone(entry.assistant_action), robust=True
            )
        return result


def _put_back(user, entry: AuditEntry) -> None:
    key = entry.target_type
    model, setting = _model(key), SETTINGS[key]
    kind = key.partition("#")[2]
    log = {"summary": f"Undid: {entry.summary}", "kind": kind, "undoes": entry}
    obj = (
        model._base_manager.select_for_update()
        .filter(pk=entry.target_id)
        .first()
    )
    if entry.action == Action.REMOVED:
        if obj is not None:
            raise UndoRefused(MOVED)
        obj = model(pk=entry.target_id)
        _assign(obj, setting, entry.changes)
        same = {name: getattr(obj, name) for name in setting.one_per}
        if same and model._base_manager.filter(**same).exists():
            raise UndoRefused(MOVED)
        obj.full_clean()
        obj.save(force_insert=True)
        _assign_extras(obj, setting, entry.changes)
        _refuse_problem(obj, setting, {row["field"] for row in entry.changes})
        added(user, obj, **log)
        return
    if obj is None:
        raise UndoRefused(GONE)
    fields = [row["field"] for row in entry.changes]
    now = read_values(obj, setting, fields)
    if any(now[row["field"]] != row["new"] for row in entry.changes):
        raise UndoRefused(MOVED)
    if entry.action == Action.ADDED:
        removed(user, obj, **log)
        obj.delete()
        return
    if setting.before_undo:
        setting.before_undo(user, obj)
    with saving(user, obj, **log):
        _assign(obj, setting, entry.changes)
        # Only what Undo writes: an old row may break a newer rule elsewhere.
        obj.clean_fields(
            exclude=[
                field.name
                for field in obj._meta.fields
                if field.name not in fields
            ]
        )
        obj.clean()
        columns = [name for name in fields if name not in setting.extras]
        if columns:
            obj.save(update_fields=columns)
        _assign_extras(obj, setting, entry.changes)
        _refuse_problem(obj, setting, set(fields))


def _refuse_problem(obj, setting: Setting, fields: set[str]) -> None:
    """The save endpoint's own checks. The transaction takes the write back."""
    problem = setting.problem and setting.problem(obj, fields)
    if problem:
        raise UndoRefused(problem)


def _assign(obj, setting: Setting, rows) -> None:
    for row in rows:
        if row["field"] in setting.extras:
            continue
        field = obj._meta.get_field(row["field"])
        value = row["old"]
        if not isinstance(field, models.JSONField) and value is not None:
            target = field.target_field if field.is_relation else field
            value = target.to_python(value)
        setattr(obj, field.attname, value)


def _assign_extras(obj, setting: Setting, rows) -> None:
    for row in rows:
        if row["field"] in setting.extras:
            setting.extras[row["field"]].write(obj, row["old"])
