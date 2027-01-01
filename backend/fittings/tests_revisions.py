"""The change history of fittings and doctrines: nothing is missed, nothing
can be altered unnoticed (fittings/revisions.py)."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, connection, transaction
from eveuniverse.models import EveType
from safedelete.config import HARD_DELETE

from app.test import TestCase
from eveonline.models import EveLocation
from fittings import revision_signals, revisions
from fittings.helpers.doctrine_admin import (
    admin_create_doctrine,
    admin_retire_doctrine,
)
from fittings.helpers.fitting_admin import (
    admin_retire_fitting,
    admin_set_skill_overrides,
)
from fittings.helpers.fitting_changes import (
    approve_fitting_change_request,
    reject_fitting_change_request,
    submit_fitting_change_request,
)
from fittings.helpers.history import PAGE_SIZE, change_history
from fittings.helpers.proposals import propose_new_fitting
from fittings.models import (
    DOCTRINE_TYPE_NON_STRATEGIC,
    AppendOnlyError,
    ChangeRevision,
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
    EveFittingHistory,
    EveFittingModuleSubstitution,
    EveFittingPod,
    EveFittingRefit,
    EveFittingSkillOverride,
)
from fittings.revisions import DOCTRINE, FITTING, changing
from fittings.tasks import check_change_history
from fittings.tests_readiness_admin import seed_types

EFT = "[Rifter, Test Rifter]\nDamage Control II"
NEW_EFT = "[Rifter, Test Rifter]\nSmall Armor Repairer II"


def versions(row, kind=FITTING):
    return list(
        ChangeRevision.objects.filter(kind=kind, object_id=row.pk).order_by(
            "number"
        )
    )


def forget_everything():
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM fittings_changerevision")
        cursor.execute("DELETE FROM fittings_changehead")


class RevisionBase(TestCase):
    def setUp(self):
        seed_types()
        self.user = User.objects.create_superuser("boss", password="x")
        self.fitting = EveFitting.objects.create(
            name="Test Rifter", eft_format=EFT, ship_id=587, description="old"
        )

    def assert_changed(self, *changes, row=None, kind=FITTING):
        """The newest version changed exactly these fields."""
        newest = versions(row or self.fitting, kind)[-1]
        self.assertEqual(sorted(changes), sorted(newest.changes))
        return newest


class CaptureTests(RevisionBase):
    def test_every_part_of_a_fitting_is_recorded(self):
        gun, other = EveType.objects.all()[:2]
        fitting = self.fitting
        self.assertEqual(1, len(versions(fitting)))

        fitting.eft_format = NEW_EFT
        fitting.save()
        self.assert_changed("eft_format")
        fitting.known_key = None
        fitting.fleet_role = "damage"
        fitting.save(update_fields=["fleet_role"])
        self.assert_changed("fleet_role")
        fitting.set_tag_slugs(["nullsec"])
        self.assert_changed("tags")

        refit = EveFittingRefit.objects.create(
            base_fitting=fitting, name="R", eft_format="[Rifter, R]"
        )
        self.assert_changed("refits")
        refit.description = "for wormholes"
        refit.save()
        self.assert_changed("refits")
        refit.delete()
        self.assertEqual([], self.assert_changed("refits").snapshot["refits"])

        swap = EveFittingModuleSubstitution.objects.create(
            fitting=fitting, preferred_module=gun, substitute_module=other
        )
        self.assert_changed("substitutions")
        swap.delete()
        self.assert_changed("substitutions")

        EveFittingSkillOverride.objects.create(
            fitting=fitting, skill=gun, level=4
        )
        self.assert_changed("skill_overrides")

        pod = EveFittingPod.objects.create(name="Pod", pod_format="Implant A")
        fitting.pods.add(pod)
        self.assert_changed("pods")
        pod.pod_format = "Implant B"
        pod.save()
        self.assertEqual(
            [{"name": "Pod", "pod_format": "Implant B"}],
            self.assert_changed("pods").snapshot["pods"],
        )
        pod.fittings.clear()
        self.assert_changed("pods")

        fitting.delete()
        self.assert_changed("status")
        fitting.undelete()
        self.assert_changed("status")

    def test_every_part_of_a_doctrine_is_recorded(self):
        doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description="d"
        )
        placement = EveDoctrineFitting.objects.create(
            doctrine=doctrine, fitting=self.fitting, role="primary"
        )
        self.assert_changed("composition", row=doctrine, kind=DOCTRINE)
        placement.role = "support"
        placement.save()
        self.assertEqual(
            [self.fitting.pk],
            versions(doctrine, DOCTRINE)[-1].snapshot["composition"][
                "support"
            ],
        )
        location = EveLocation.objects.create(
            location_id=1, location_name="Home", solar_system_id=1
        )
        doctrine.locations.set([location])
        self.assert_changed("location_ids", row=doctrine, kind=DOCTRINE)
        doctrine.description = "new"
        doctrine.save()
        self.assert_changed("description", row=doctrine, kind=DOCTRINE)
        doctrine.delete()
        self.assert_changed("status", row=doctrine, kind=DOCTRINE)

    def test_a_save_that_changes_nothing_writes_nothing(self):
        self.fitting.save()
        EveFittingPod.objects.create(name="Unused")
        self.assertEqual(1, len(versions(self.fitting)))

    def test_deleting_for_good_keeps_the_history(self):
        pk = self.fitting.pk
        self.fitting.delete(force_policy=HARD_DELETE)
        rows = ChangeRevision.objects.filter(kind=FITTING, object_id=pk)
        self.assertEqual("deleted", rows.first().snapshot["status"])
        self.assertEqual(EFT, rows.first().snapshot["eft_format"])
        self.assertEqual(2, len(change_history(FITTING, pk)))
        self.assertEqual({"problems": 0, "missed": 0}, check_change_history())

    def test_a_change_that_cannot_be_recorded_is_not_made(self):
        self.fitting.description = "new"
        with patch.object(revisions, "_append", side_effect=IntegrityError):
            with self.assertRaises(IntegrityError), transaction.atomic():
                self.fitting.save()
        self.fitting.refresh_from_db()
        self.assertEqual("old", self.fitting.description)

    def test_every_related_model_is_watched(self):
        """A new model hanging off a fitting or doctrine must be recorded,
        or listed here with the reason it isn't."""
        not_content = {
            "EveFittingHistory",  # the older history itself
            "EveDoctrineHistory",
            "EveFittingChangeRequest",  # its own record, kept forever
            "EveDoctrineChangeRequest",
        }
        for model in (EveFitting, EveDoctrine):
            for relation in model._meta.related_objects:
                related = relation.related_model
                if related._meta.app_label != "fittings":
                    continue
                if related.__name__ in not_content:
                    continue
                with self.subTest(related.__name__):
                    self.assertIn(related, revision_signals.OWNERS)
            for relation in model._meta.many_to_many:
                self.assertIn(
                    relation.remote_field.through, revision_signals.LINKS
                )

    def test_every_fitting_column_is_in_the_snapshot(self):
        housekeeping = {
            "id",
            "deleted",  # as status
            "deleted_by_cascade",
            "created_at",
            "updated_at",
            "latest_version",
        }
        doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description="d"
        )
        for row in (self.fitting, doctrine):
            columns = {f.name for f in row._meta.fields} - housekeeping
            kind = FITTING if row is self.fitting else DOCTRINE
            stored = revisions.OBJECTS[kind]().get(pk=row.pk)
            self.assertLessEqual(columns, set(revisions.snapshot_of(stored)))

    def test_every_column_of_a_related_row_is_recorded_or_left_out(self):
        """A new column fails here: record it, or say in docs/fittings.md
        that it isn't."""
        housekeeping = {
            "id",
            "created_at",
            "updated_at",
            "deleted",
            "deleted_by_cascade",
        }
        for model, recorded, left_out in (
            (
                EveFittingRefit,
                {"name", "eft_format", "description"},
                {"base_fitting", "needs_review"},
            ),
            (
                EveFittingPod,
                {"name", "pod_format"},
                {"priority", "description"},
            ),
            (
                EveFittingModuleSubstitution,
                {"preferred_module", "substitute_module", "notes"},
                {"fitting"},
            ),
            (
                EveFittingSkillOverride,
                {"skill", "action", "tier", "level", "note"},
                {"fitting", "updated_by"},
            ),
            (
                EveDoctrineFitting,
                {"fitting", "role", "fleet_role", "capital_order", "variant"},
                {"doctrine"},
            ),
        ):
            with self.subTest(model.__name__):
                columns = {f.name for f in model._meta.fields} - housekeeping
                self.assertEqual(recorded | left_out, columns)

    def test_a_row_moved_to_another_fitting_changes_both(self):
        other = EveFitting.objects.create(
            name="Other Rifter",
            eft_format="[Rifter, Other Rifter]",
            ship_id=587,
        )
        refit = EveFittingRefit.objects.create(
            base_fitting=self.fitting, name="R", eft_format="[Rifter, R]"
        )
        refit.base_fitting = other
        refit.save()
        self.assertEqual([], self.assert_changed("refits").snapshot["refits"])
        moved = self.assert_changed("refits", row=other)
        self.assertEqual("R", moved.snapshot["refits"][0]["name"])

    def test_a_pod_deleted_for_good_changes_its_fittings_at_once(self):
        pod = EveFittingPod.objects.create(name="Pod", pod_format="Snake")
        self.fitting.pods.add(pod)
        self.assert_changed("pods")
        pod.delete(force_policy=HARD_DELETE)
        newest = self.assert_changed("pods")
        self.assertEqual("system", newest.source)
        self.assertEqual([], newest.snapshot["pods"])

    def test_retiring_a_location_is_no_change_to_its_doctrines(self):
        place = EveLocation.objects.create(
            location_id=60000001,
            location_name="Rens",
            solar_system_id=1,
            solar_system_name="Rens",
        )
        doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description="d"
        )
        doctrine.locations.add(place)
        place.delete()
        self.assertEqual({"problems": 0, "missed": 0}, check_change_history())
        self.assertEqual(
            [place.pk],
            versions(doctrine, DOCTRINE)[-1].snapshot["location_ids"],
        )

    def test_a_related_save_that_cannot_be_recorded_is_not_made(self):
        with patch.object(
            revisions, "_append", side_effect=IntegrityError
        ), self.assertRaises(IntegrityError), transaction.atomic():
            EveFittingRefit.objects.create(
                base_fitting=self.fitting, name="R", eft_format="[Rifter, R]"
            )
        self.assertEqual(0, self.fitting.refits.count())


class WhoAndWhyTests(RevisionBase):
    def test_an_approved_request_names_both_people_and_the_reason(self):
        proposer = User.objects.create_superuser("proposer", password="x")
        request = submit_fitting_change_request(
            self.fitting,
            change_kind="fitting_versioned",
            payload={"eft_format": NEW_EFT, "tags": ["nullsec"]},
            user=proposer,
            note="cheaper guns",
        )
        self.assertEqual(1, len(versions(self.fitting)))
        approve_fitting_change_request(request, self.user)
        # EFT and tags are one change, so one version.
        self.assertEqual(2, len(versions(self.fitting)))
        newest = self.assert_changed("eft_format", "tags")
        self.assertEqual("request", newest.source)
        self.assertEqual("boss", newest.actor_name)
        self.assertEqual("proposer", newest.proposed_by_name)
        self.assertEqual(request.pk, newest.change_request_id)
        self.assertEqual("cheaper guns", newest.note)

    def test_a_proposed_fit_has_no_history_until_it_is_approved(self):
        class Body:
            eft_format = "[Rifter, Second Rifter]\nDamage Control II"
            name = None
            description = "d"
            tags = []
            note = "why"
            preview = False

        for decide, expected in (
            (reject_fitting_change_request, []),
            (approve_fitting_change_request, ["request"]),
        ):
            _, request = propose_new_fitting(self.user, Body)
            decide(request, self.user)
            found = versions(request.fitting)
            self.assertEqual(expected, [row.source for row in found])
        self.assertEqual("live", found[0].snapshot["status"])
        self.assertEqual({"problems": 0, "missed": 0}, check_change_history())

    def test_direct_edits_name_the_person(self):
        class Override:
            skill_id = 3300
            action = "set_level"
            tier = "core"
            level = 4
            note = ""

        admin_set_skill_overrides(self.user, self.fitting, [Override], None)
        newest = self.assert_changed("skill_overrides")
        self.assertEqual(
            ("direct", "boss"), (newest.source, newest.actor_name)
        )
        admin_retire_fitting(self.user, self.fitting)
        self.assertEqual("boss", self.assert_changed("status").actor_name)

        class Body:
            name = "Doc"
            type = DOCTRINE_TYPE_NON_STRATEGIC
            description = "d"

        with patch(
            "fittings.helpers.doctrine_admin.validate_doctrine_values",
            return_value={
                "name": "Doc",
                "type": DOCTRINE_TYPE_NON_STRATEGIC,
                "description": "d",
                "composition": {"primary": [self.fitting.pk]},
            },
        ):
            doctrine = admin_create_doctrine(self.user, Body)
        created = versions(doctrine, DOCTRINE)
        self.assertEqual(["direct"], [row.source for row in created])
        admin_retire_doctrine(self.user, doctrine)
        self.assert_changed("status", row=doctrine, kind=DOCTRINE)

    def test_the_django_admin_records_who_saved(self):
        self.client.force_login(self.user)
        path = f"/admin/fittings/evefitting/{self.fitting.pk}/change/"
        page = self.client.get(path)
        self.assertEqual(200, page.status_code)
        form = page.context["adminform"].form
        data = {
            form.add_prefix(name): form.initial[name]
            for name in form.fields
            if form.initial.get(name)
        }
        for formset in page.context["inline_admin_formsets"]:
            management = formset.formset.management_form
            data.update(
                {
                    management.add_prefix(name): value
                    for name, value in management.initial.items()
                }
            )
        data["fleet_role"] = "damage"
        saved = self.client.post(path, data)
        self.assertEqual(302, saved.status_code)
        newest = self.assert_changed("fleet_role")
        self.assertEqual(("admin", "boss"), (newest.source, newest.actor_name))

    def test_a_failed_change_leaves_no_version(self):
        with self.assertRaises(ValueError):
            with changing(self.user, "direct"):
                self.fitting.description = "new"
                self.fitting.save()
                raise ValueError
        self.assertEqual(1, len(versions(self.fitting)))


class CatchUpTests(RevisionBase):
    def test_a_change_no_signal_sees_is_recorded_by_the_check(self):
        EveFitting.objects.filter(pk=self.fitting.pk).update(description="raw")
        self.assertEqual({"problems": 0, "missed": 1}, check_change_history())
        self.assertEqual("outside", self.assert_changed("description").source)
        self.assertEqual({"problems": 0, "missed": 0}, check_change_history())

    def test_a_missed_change_is_told_apart_from_the_next_one(self):
        EveFitting.objects.filter(pk=self.fitting.pk).update(description="raw")
        self.fitting.refresh_from_db()
        with changing(self.user, "direct"):
            self.fitting.eft_format = NEW_EFT
            self.fitting.save()
        _, missed, edited = versions(self.fitting)
        self.assertEqual(
            ("outside", ["description"]), (missed.source, missed.changes)
        )
        self.assertEqual(
            ("direct", ["eft_format"]), (edited.source, edited.changes)
        )

    def test_a_row_deleted_in_the_database_is_noticed(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM fittings_evefitting WHERE id = %s",
                [self.fitting.pk],
            )
        self.assertEqual({"problems": 0, "missed": 1}, check_change_history())
        self.assertEqual(
            "deleted", versions(self.fitting)[-1].snapshot["status"]
        )

    def test_a_field_recorded_from_now_on_is_not_a_change(self):
        grown = revisions.snapshot_of
        with patch.object(
            revisions,
            "snapshot_of",
            lambda row: {**grown(row), "colour": "rust"},
        ):
            self.assertEqual(
                {"problems": 0, "missed": 0}, check_change_history()
            )
            newest = versions(self.fitting)[-1]
            self.assertEqual("baseline", newest.source)
            self.assertEqual("rust", newest.snapshot["colour"])
            self.assertEqual([], newest.changes)
            check_change_history()
            self.assertEqual(2, len(versions(self.fitting)))

    def test_the_older_history_is_imported_with_who_approved_it(self):
        request = submit_fitting_change_request(
            self.fitting,
            change_kind="fitting_versioned",
            payload={"eft_format": NEW_EFT},
            user=self.user,
            note="cheaper guns",
        )
        approve_fitting_change_request(request, self.user)
        # Later, something the older history never followed.
        EveFittingRefit.objects.create(
            base_fitting=self.fitting, name="R", eft_format="[Rifter, R]"
        )
        # As if this history didn't exist yet.
        forget_everything()
        self.assertEqual(1, EveFittingHistory.objects.count())
        self.assertEqual({"problems": 0, "missed": 0}, check_change_history())
        old, approved, now = versions(self.fitting)
        self.assertEqual("legacy", old.source)
        self.assertEqual(EFT, old.snapshot["eft_format"])
        self.assertEqual(self.fitting.created_at, old.created_at)
        self.assertEqual("legacy", approved.source)
        self.assertEqual(["eft_format"], approved.changes)
        self.assertEqual("boss", approved.actor_name)
        self.assertEqual("cheaper guns", approved.note)
        self.assertNotIn("refits", approved.snapshot)
        # Nobody is named for what isn't known, and it isn't back-dated.
        self.assertEqual("baseline", now.source)
        self.assertEqual("", now.actor_name)
        self.assertGreater(now.created_at, approved.created_at)
        self.assertEqual("R", now.snapshot["refits"][0]["name"])


class TamperTests(RevisionBase):
    def setUp(self):
        super().setUp()
        for text in ("two", "three"):
            self.fitting.description = text
            self.fitting.save()

    def test_versions_cannot_be_changed_in_code(self):
        row = versions(self.fitting)[0]
        with self.assertRaises(AppendOnlyError):
            row.save()
        with self.assertRaises(AppendOnlyError):
            row.delete()
        rows = ChangeRevision.objects.all()
        for refused in (
            rows.delete,
            lambda: rows.update(note="x"),
            lambda: ChangeRevision.objects.bulk_update([row], ["note"]),
        ):
            with self.assertRaises(AppendOnlyError):
                refused()

    def test_the_admin_is_read_only(self):
        self.client.force_login(self.user)
        row = versions(self.fitting)[0]
        path = "/admin/fittings/changerevision/"
        self.assertEqual(200, self.client.get(path).status_code)
        self.assertEqual(
            200, self.client.get(f"{path}{row.pk}/change/").status_code
        )
        self.assertEqual(
            403, self.client.get(f"{path}{row.pk}/delete/").status_code
        )
        self.assertEqual(403, self.client.get(f"{path}add/").status_code)

    def test_an_edited_version_is_reported(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE fittings_changerevision SET actor_name = 'x' "
                "WHERE number = 2"
            )
        with self.assertLogs("fittings.tasks", "ERROR") as logs:
            self.assertEqual(1, check_change_history()["problems"])
        self.assertIn("revision #2 was edited", logs.output[0])

    def test_a_removed_version_is_reported(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM fittings_changerevision WHERE number = 1"
            )
        with self.assertLogs("fittings.tasks", "ERROR") as logs:
            check_change_history()
        self.assertIn("is missing", logs.output[0])

    def test_removed_newest_versions_are_reported_from_then_on(self):
        for condition in ("number = 3", "1 = 1"):
            with self.subTest(condition):
                with connection.cursor() as cursor:
                    cursor.execute(
                        f"DELETE FROM fittings_changerevision WHERE {condition}"
                    )
                with self.assertLogs("fittings.tasks", "ERROR") as logs:
                    check_change_history()
                self.assertIn("were removed", logs.output[0])
                # The next versions don't close the gap.
                self.fitting.description += " more"
                self.fitting.save()
                with self.assertLogs("fittings.tasks", "ERROR") as logs:
                    check_change_history()
                self.assertIn("is missing", logs.output[0])

    def test_a_rebuilt_newest_version_does_not_match_its_head(self):
        row = versions(self.fitting)[-1]
        row.actor_name = "someone else"
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE fittings_changerevision SET actor_name = %s, hash = %s"
                " WHERE id = %s",
                [row.actor_name, revisions.revision_hash(row), row.pk],
            )
        with self.assertLogs("fittings.tasks", "ERROR") as logs:
            self.assertEqual(1, check_change_history()["problems"])
        self.assertIn("isn't its head", logs.output[0])

    def test_the_admin_still_retires_what_has_older_history(self):
        self.assertEqual(2, self.fitting.version_history.count())
        self.client.force_login(self.user)
        path = f"/admin/fittings/evefitting/{self.fitting.pk}/delete/"
        self.assertEqual(200, self.client.get(path).status_code)
        self.assertEqual(
            302, self.client.post(path, {"post": "yes"}).status_code
        )
        self.assertTrue(
            self.fitting.change_requests.filter(
                change_kind="fitting_delete"
            ).exists()
        )
        doctrine = EveDoctrine.objects.create(
            name="Doc", type=DOCTRINE_TYPE_NON_STRATEGIC, description="d"
        )
        doctrine.description = "e"
        doctrine.save()
        self.assertEqual(1, doctrine.version_history.count())
        path = f"/admin/fittings/evedoctrine/{doctrine.pk}/delete/"
        self.assertEqual(200, self.client.get(path).status_code)
        self.assertEqual(
            302, self.client.post(path, {"post": "yes"}).status_code
        )


class HistoryPageTests(RevisionBase):
    def test_versions_say_what_changed(self):
        gun, other = EveType.objects.order_by("name")[:2]
        with changing(self.user, "direct"):
            EveFittingModuleSubstitution.objects.create(
                fitting=self.fitting,
                preferred_module=gun,
                substitute_module=other,
                notes="when out",
            )
            EveFittingRefit.objects.create(
                base_fitting=self.fitting, name="R", eft_format="[Rifter, R]"
            )
        newest, first = change_history(FITTING, self.fitting.pk)
        self.assertEqual("boss", newest["actor"])
        self.assertEqual(
            {
                "refit R": "[Rifter, R]",
                "module swaps": f"{gun.name} -> {other.name} (when out)",
            },
            {c["label"]: c["lines"][0]["text"] for c in newest["changes"]},
        )
        # Restoring puts back the fit, not its refits or swaps.
        self.assertEqual([], first["diffs"])

    def test_a_long_history_comes_in_pages(self):
        for number in range(PAGE_SIZE + 1):
            self.fitting.description = f"d{number}"
            self.fitting.save()
        page = change_history(FITTING, self.fitting.pk)
        self.assertEqual(PAGE_SIZE, len(page))
        self.assertTrue(page[-1]["changes"])
        rest = change_history(FITTING, self.fitting.pk, page[-1]["number"])
        self.assertEqual([2, 1], [row["number"] for row in rest])

    def test_a_page_costs_the_same_however_many_versions(self):
        self.fitting.description = "two"
        self.fitting.save()
        with self.assertNumQueries(13):
            change_history(FITTING, self.fitting.pk)
        for number in range(10):
            self.fitting.description = f"d{number}"
            self.fitting.save()
        with self.assertNumQueries(13):
            change_history(FITTING, self.fitting.pk)
