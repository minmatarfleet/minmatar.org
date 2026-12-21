"""Doctrine and fitting overhaul, December 2026.

Applies the agreed changes in 0046_doctrine_overhaul.json: corrections,
standard modules, fit names and the support ships missing from doctrines.

Targets are found by name, never by id. A change whose target or expected
text isn't there exactly is skipped and logged, so this does nothing on a
database without these fits and is safe to run twice. What each fit and
doctrine looked like before is kept in its history, and the site can restore
it from there; deleted fits are soft-deleted.
"""

import json
import logging
import re
import uuid
from collections import defaultdict
from pathlib import Path

from django.db import migrations
from django.utils import timezone

logger = logging.getLogger(__name__)

CHANGES_FILE = Path(__file__).with_suffix(".json")

DOCTRINE_ROLES = (
    "primary",
    "secondary",
    "support",
    "utility",
    "alts",
    "capitals",
)


class Skip(Exception):
    """A change that can't be applied as written."""


def _split(eft):
    """EFT lines and the line ending to join them with again."""
    newline = "\r\n" if "\r\n" in eft else "\n"
    return eft.replace("\r\n", "\n").split("\n"), newline


def _replace_fitted_module(eft, change):
    lines, newline = _split(eft)
    old, new = change["old"], change["new"]
    hits = [
        i
        for i, line in enumerate(lines)
        if line == old or line.startswith(f"{old}, ")
    ]
    if len(hits) != change["count"]:
        raise Skip(f"{len(hits)} of {old!r} fitted, not {change['count']}")
    for i in hits:
        lines[i] = new + lines[i][len(old) :]
    return newline.join(lines)


def _replace_line(eft, change):
    lines, newline = _split(eft)
    if lines.count(change["old"]) != 1:
        raise Skip(f"no single line {change['old']!r}")
    at = lines.index(change["old"])
    lines[at : at + 1] = [change["new"]] if "new" in change else []
    return newline.join(lines)


def _replace_text(eft, change):
    lines, newline = _split(eft)
    text = "\n".join(lines)
    if text.count(change["old"]) != 1:
        raise Skip(f"text {change['old']!r} isn't there once")
    text = text.replace(change["old"], change["new"])
    return newline.join(text.split("\n"))


def _add_cargo(eft, change):
    lines, newline = _split(eft.rstrip())
    missing = [line for line in change["lines"] if line not in lines]
    if not missing:
        raise Skip("already in cargo")
    return newline.join(lines + missing)


def _rename_header(eft, hull, old, new):
    lines, newline = _split(eft)
    if lines[0].strip() != f"[{hull}, {old}]":
        raise Skip(f"unexpected EFT header {lines[0]!r}")
    lines[0] = f"[{hull}, {new}]"
    return newline.join(lines)


def _replace_description(description, change):
    if description.count(change["old"]) != 1:
        raise Skip(f"text {change['old']!r} isn't there once")
    text = description.replace(change["old"], change["new"])
    if not change["new"]:
        text = re.sub(r"(\r?\n[ \t]*){3,}", "\n\n", text).strip()
    return text


EFT_OPS = {
    "eft_replace_fitted_module": _replace_fitted_module,
    "eft_replace_line": _replace_line,
    "eft_remove_line": _replace_line,
    "eft_replace_text": _replace_text,
    "eft_add_cargo": _add_cargo,
}


class Overhaul:
    def __init__(self, apps, alias):
        def rows(model):
            return apps.get_model("fittings", model)._base_manager.using(alias)

        self.fittings = rows("EveFitting")
        self.fitting_history = rows("EveFittingHistory")
        self.refits = rows("EveFittingRefit")
        self.tags = rows("EveFittingTag")
        self.doctrines = rows("EveDoctrine")
        self.doctrine_history = rows("EveDoctrineHistory")
        self.doctrine_fittings = rows("EveDoctrineFitting")
        self.applied = 0
        self.skipped = 0

    # -- targets

    @staticmethod
    def _one(queryset):
        found = list(queryset[:2])
        return found[0] if len(found) == 1 else None

    def _fitting(self, name, hull=None):
        fitting = self._one(
            self.fittings.filter(name=name, deleted__isnull=True)
        )
        if fitting and hull:
            header = fitting.eft_format.lstrip().split("\n")[0]
            if not header.startswith(f"[{hull},"):
                return None
        return fitting

    def _target(self, change):
        target = change["target"]
        if target["model"] == "doctrine":
            return self._one(
                self.doctrines.filter(
                    name=target["name"], deleted__isnull=True
                )
            )
        if target["model"] == "fitting":
            return self._fitting(target["name"], target["hull"])
        base = self._fitting(target["parent_fitting_name"], target["hull"])
        return base and self._one(
            self.refits.filter(base_fitting_id=base.pk, name=target["name"])
        )

    # -- log

    def _log_applied(self, change):
        self.applied += 1
        logger.info("Applied %s: %s", change["op"], change["target"]["name"])

    def _log_skipped(self, change, why):
        self.skipped += 1
        logger.warning(
            "Skipped %s: %s: %s", change["op"], change["target"]["name"], why
        )

    # -- doctrines

    def _doctrine_op(self, doctrine, change, fitting):
        if fitting is None:
            raise Skip(f"no fitting {change['fitting']['name']!r}")
        placed = self.doctrine_fittings.filter(
            doctrine_id=doctrine.pk, fitting_id=fitting.pk
        )
        if change["op"] == "doctrine_add_fitting":
            if placed.exists():
                raise Skip("already in the doctrine")
            return lambda: self.doctrine_fittings.create(
                doctrine_id=doctrine.pk,
                fitting_id=fitting.pk,
                role=change["role"],
            )
        placed = placed.filter(role=change["role"])
        if not placed.exists():
            raise Skip(f"not in the doctrine as {change['role']}")
        return placed.delete

    def _save_doctrine_history(self, doctrine):
        composition = {role: [] for role in DOCTRINE_ROLES}
        for role, fitting_id in self.doctrine_fittings.filter(
            doctrine_id=doctrine.pk
        ).values_list("role", "fitting_id"):
            if role in composition:
                composition[role].append(fitting_id)
        self.doctrine_history.create(
            doctrine_id=doctrine.pk,
            superseded_version_id=doctrine.latest_version,
            name=doctrine.name,
            type=doctrine.type,
            description=doctrine.description,
            composition={k: sorted(v) for k, v in composition.items()},
            location_ids=sorted(
                doctrine.locations.values_list("pk", flat=True)
            ),
        )
        self.doctrines.filter(pk=doctrine.pk).update(
            latest_version=str(uuid.uuid4()), updated_at=timezone.now()
        )

    def change_doctrines(self, changes):
        saved = set()
        for change, doctrine, fitting in changes:
            try:
                write = self._doctrine_op(doctrine, change, fitting)
            except Skip as why:
                self._log_skipped(change, why)
                continue
            if doctrine.pk not in saved:
                self._save_doctrine_history(doctrine)
                saved.add(doctrine.pk)
            write()
            self._log_applied(change)

    # -- fittings

    def delete_fittings(self, changes, renames):
        """Before any rename: a deleted fit's name may be taken over.

        `renames`: {new name: the live fit that will take it, or None}.
        """
        for change, fitting in changes:
            if renames.get(fitting.name, fitting) is None:
                # An earlier run already gave the name to the fit we keep.
                self._log_skipped(change, "its name was already taken over")
                continue
            if self.doctrine_fittings.filter(
                fitting_id=fitting.pk, doctrine__deleted__isnull=True
            ).exists():
                self._log_skipped(change, "still in a doctrine")
                continue
            self.fittings.filter(pk=fitting.pk).update(deleted=timezone.now())
            self._log_applied(change)

    def _fitting_op(self, fitting, change, new_tags):
        """Change the row in memory (or note a tag to add), or raise Skip."""
        op = change["op"]
        if op in EFT_OPS:
            fitting.eft_format = EFT_OPS[op](fitting.eft_format, change)
        elif op == "description_replace":
            fitting.description = _replace_description(
                fitting.description, change
            )
        elif op == "tag_add":
            tag = self.tags.filter(slug=change["tag"]).first()
            if tag is None or fitting.tags.filter(pk=tag.pk).exists():
                raise Skip("no such tag, or already tagged")
            new_tags.append(tag)
        elif op == "rename":
            old, new = change["old"], change["new"]
            if self.fittings.filter(name=new, deleted__isnull=True).exists():
                raise Skip(f"{new!r} is taken")
            fitting.eft_format = _rename_header(
                fitting.eft_format, change["target"]["hull"], old, new
            )
            fitting.name = new
            aliases = fitting.aliases or ""
            if old not in [a.strip() for a in aliases.split(",")]:
                fitting.aliases = f"{aliases}, {old}" if aliases else old

    def _save_fitting(self, before, fitting, new_tags):
        self.fitting_history.create(
            fitting_id=before.pk,
            superseded_version_id=before.latest_version,
            name=before.name,
            ship_id=before.ship_id,
            eft_format=before.eft_format,
            description=before.description,
            aliases=before.aliases,
            minimum_pod=before.minimum_pod,
            recommended_pod=before.recommended_pod,
            tags=sorted(before.tags.values_list("slug", flat=True)),
        )
        self.fittings.filter(pk=fitting.pk).update(
            name=fitting.name,
            eft_format=fitting.eft_format,
            description=fitting.description,
            aliases=fitting.aliases,
            latest_version=str(uuid.uuid4()),
            updated_at=timezone.now(),
        )
        if new_tags:
            fitting.tags.add(*new_tags)

    def change_fittings(self, changes):
        """`changes`: {fitting pk: [(change, refit or None)]}."""
        for fitting_id, rows in changes.items():
            before = self.fittings.get(pk=fitting_id)
            fitting = self.fittings.get(pk=fitting_id)
            new_tags, refits, changed = [], {}, False
            for change, refit in rows:
                try:
                    if refit is None:
                        self._fitting_op(fitting, change, new_tags)
                    else:
                        refit = refits.get(refit.pk, refit)
                        refit.eft_format = EFT_OPS[change["op"]](
                            refit.eft_format, change
                        )
                        refits[refit.pk] = refit
                except Skip as why:
                    self._log_skipped(change, why)
                    continue
                changed = True
                self._log_applied(change)
            for refit in refits.values():
                self.refits.filter(pk=refit.pk).update(
                    eft_format=refit.eft_format, updated_at=timezone.now()
                )
            if changed:
                # Also for a refit alone: the fit's version is what makes
                # pilots' readiness recompute.
                self._save_fitting(before, fitting, new_tags)

    def run(self, changes):
        # Find every target first: renames would hide the later ones.
        found = [(change, self._target(change)) for change in changes]
        if not any(target for _, target in found):
            return
        renames = {
            change["new"]: target
            for change, target in found
            if change["op"] == "rename"
        }
        doctrines, deletes, fittings = [], [], defaultdict(list)
        for change, target in found:
            if target is None:
                self._log_skipped(change, "no single match")
            elif change["target"]["model"] == "doctrine":
                fitting = self._fitting(change["fitting"]["name"])
                doctrines.append((change, target, fitting))
            elif change["op"] == "fitting_delete":
                deletes.append((change, target))
            elif change["target"]["model"] == "refit":
                fittings[target.base_fitting_id].append((change, target))
            else:
                fittings[target.pk].append((change, None))
        self.change_doctrines(doctrines)
        self.delete_fittings(deletes, renames)
        self.change_fittings(fittings)
        logger.info(
            "Doctrine overhaul: %s applied, %s skipped",
            self.applied,
            self.skipped,
        )


def apply_overhaul(apps, schema_editor):
    changes = json.loads(CHANGES_FILE.read_text(encoding="utf-8"))
    overhaul = Overhaul(apps, schema_editor.connection.alias)
    overhaul.run(changes)
    return overhaul


def forwards(apps, schema_editor):
    apply_overhaul(apps, schema_editor)


class Migration(migrations.Migration):

    dependencies = [
        ("fittings", "0045_fitting_change_request_submit_note"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
