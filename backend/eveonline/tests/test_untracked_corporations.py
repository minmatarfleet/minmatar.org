"""Untracked corporations (tracked=False) are names kept for pilots'
corporation histories: never synced from ESI, listed, searched or given a
page. Tracked corporations behave as before."""

from datetime import timedelta
from unittest.mock import patch

import factory
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.db import connection
from django.db.models import signals
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from app.test import TestCase
from app.testing import auth_headers
from eveonline.client import EsiResponse
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID
from eveonline.endpoints.characters._helpers import (
    maybe_populate_ceo_corporation,
)
from eveonline.helpers.corporations.slugs import corporation_for_slug
from eveonline.helpers.corporations.update import (
    sync_alliance_corporations_from_esi,
    update_corporation_populate,
)
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterCorporationHistory,
    EveCorporation,
    EveCorporationContract,
)
from eveonline.tasks import characters as character_tasks
from eveonline.tasks.corporations import (
    refresh_corporation_on_request,
    refresh_corporation_profile_stats,
    update_corporation,
)

CORPORATIONS_URL = "/api/eveonline/corporations/corporations"
NPC_CORPORATION_ID = 1000044  # School of Applied Knowledge
OUTSIDE_CORPORATION_ID = 98638996
POPULATE_ESI = "eveonline.models.corporations.EsiClient"
ADMIN_LIST = "/admin/eveonline/evecorporation/"


def _untracked(corporation_id, name):
    return EveCorporation.objects.create(
        corporation_id=corporation_id,
        name=name,
        tracked=False,
        recruitment_active=False,
    )


class UntrackedCorporationFixture(TestCase):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        cache.clear()
        self.client = Client()
        self.alliance = EveAlliance.objects.create(
            alliance_id=MINMATAR_FLEET_ALLIANCE_ID,
            name="Minmatar Fleet Alliance",
            ticker="FL33T",
        )
        self.ours = EveCorporation.objects.create(
            corporation_id=98726134,
            name="Rattini Tribe",
            ticker="RTT",
            alliance=self.alliance,
        )
        self.npc = _untracked(
            NPC_CORPORATION_ID, "School of Applied Knowledge"
        )
        self.outside = _untracked(
            OUTSIDE_CORPORATION_ID, "Regiment Of Naga Association"
        )


class UntrackedCorporationsAreNotListedTests(UntrackedCorporationFixture):
    def test_get_corporations_lists_tracked_corporations_only(self):
        for corporation_type in ("", "?corporation_type=alliance"):
            with self.subTest(corporation_type=corporation_type):
                response = self.client.get(CORPORATIONS_URL + corporation_type)

                self.assertEqual(200, response.status_code)
                self.assertEqual(
                    [98726134],
                    [row["corporation_id"] for row in response.json()],
                )

    def test_get_corporations_takes_the_same_queries_for_many(self):
        """One query, however many corporations (untracked included)."""
        with CaptureQueriesContext(connection) as few:
            self.client.get(CORPORATIONS_URL)
        for index in range(5):
            EveCorporation.objects.create(
                corporation_id=98800000 + index,
                name=f"Ours {index}",
                alliance=self.alliance,
            )
            _untracked(98900000 + index, f"Outside {index}")

        with self.assertNumQueries(len(few)):
            response = self.client.get(CORPORATIONS_URL)

        self.assertEqual(6, len(response.json()))

    def test_untracked_corporation_has_no_page(self):
        for corporation_id in (NPC_CORPORATION_ID, OUTSIDE_CORPORATION_ID):
            with self.subTest(corporation_id=corporation_id):
                for path in ("", "/info"):
                    response = self.client.get(
                        f"{CORPORATIONS_URL}/{corporation_id}{path}",
                        **auth_headers(self.user),
                    )
                    self.assertEqual(404, response.status_code, path)
        response = self.client.get(
            f"{CORPORATIONS_URL}/98726134", **auth_headers(self.user)
        )
        self.assertEqual(200, response.status_code)

    def test_slug_finds_tracked_corporations_only(self):
        self.assertIsNone(corporation_for_slug("school-of-applied-knowledge"))
        self.assertIsNone(corporation_for_slug("regiment-of-naga-association"))
        self.assertEqual(
            self.ours.pk, corporation_for_slug("rattini-tribe").pk
        )

    def test_a_cached_slug_of_a_corporation_now_untracked_is_not_served(
        self,
    ):
        tracked = EveCorporation.objects.create(
            corporation_id=98000050, name="Gone Quiet"
        )
        self.assertEqual(tracked.pk, corporation_for_slug("gone-quiet").pk)
        EveCorporation.objects.filter(pk=tracked.pk).update(tracked=False)

        self.assertIsNone(corporation_for_slug("gone-quiet"))


class UntrackedCorporationsAreNotSyncedTests(UntrackedCorporationFixture):
    def test_update_corporation_makes_no_esi_call(self):
        with patch(POPULATE_ESI) as esi:
            for task in (
                update_corporation,
                refresh_corporation_on_request,
                update_corporation_populate,
            ):
                with self.subTest(task=task.__name__):
                    task(NPC_CORPORATION_ID)
                    task(OUTSIDE_CORPORATION_ID)

        esi.assert_not_called()
        self.assertEqual(
            "School of Applied Knowledge",
            EveCorporation.objects.get(corporation_id=NPC_CORPORATION_ID).name,
        )

    def test_profile_stats_skip_an_untracked_corporation(self):
        self.assertEqual(
            0, refresh_corporation_profile_stats(NPC_CORPORATION_ID)
        )
        self.assertEqual(1, refresh_corporation_profile_stats(98726134))

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_adding_a_director_token_never_deletes_an_npc_name_row(self):
        """populate() deletes an NPC corporation (ceo_id 1): a pilot in an
        NPC corporation adding a director token must not remove its name."""
        # pylint: disable-next=import-outside-toplevel
        from eveonline.endpoints.characters._helpers import TokenType

        character = EveCharacter.objects.create(
            character_id=91000010,
            character_name="Starter Pilot",
            corporation_id=NPC_CORPORATION_ID,
        )
        with patch(POPULATE_ESI) as esi:
            esi.return_value.get_corporation.return_value = EsiResponse(
                response_code=200,
                data={
                    "name": "School of Applied Knowledge",
                    "ticker": "SCHO",
                    "member_count": 1,
                    "ceo_id": 1,
                },
            )
            maybe_populate_ceo_corporation(character, TokenType.DIRECTOR)

        esi.assert_not_called()
        self.assertTrue(
            EveCorporation.objects.filter(
                corporation_id=NPC_CORPORATION_ID
            ).exists()
        )

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_an_untracked_corporation_joining_our_alliance_is_tracked(self):
        """sync_alliance_corporations_from_esi promotes a name row it finds
        in one of our alliances: tracked, recruiting, and populated."""
        alliance_esi = patch(
            "eveonline.helpers.corporations.update.EsiClient"
        ).start()
        self.addCleanup(patch.stopall)
        alliance_esi.return_value.get_alliance_corporations.return_value = (
            EsiResponse(
                response_code=200, data=[98726134, OUTSIDE_CORPORATION_ID]
            )
        )
        populate_esi = patch(POPULATE_ESI).start()
        populate_esi.return_value.get_corporation.return_value = EsiResponse(
            response_code=200,
            data={
                "name": "Regiment Of Naga Association",
                "ticker": "NAGA",
                "member_count": 42,
                "ceo_id": 0,
                "alliance_id": MINMATAR_FLEET_ALLIANCE_ID,
            },
        )

        self.assertEqual(0, sync_alliance_corporations_from_esi())

        self.outside.refresh_from_db()
        self.assertTrue(self.outside.tracked)
        self.assertTrue(self.outside.recruitment_active)
        self.assertEqual("NAGA", self.outside.ticker)
        self.assertEqual(42, self.outside.member_count)
        self.assertEqual(self.alliance.pk, self.outside.alliance_id)
        populate_esi.return_value.get_corporation.assert_called_once_with(
            OUTSIDE_CORPORATION_ID
        )


class UntrackedCorporationsAreNotSearchedTests(UntrackedCorporationFixture):
    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def test_affiliation_type_search_offers_tracked_corporations(self):
        # pylint: disable-next=import-outside-toplevel
        from groups.helpers.affiliation_types import search_corporations
        from groups.models import (  # pylint: disable=import-outside-toplevel
            AffiliationType,
        )

        affiliation = AffiliationType.objects.create(
            name="Allies",
            group=Group.objects.create(name="Allies"),
            priority=1,
        )
        self.assertEqual([], search_corporations(affiliation, "School"))
        self.assertEqual(
            [self.ours], search_corporations(affiliation, "Rattini")
        )
        self.assertEqual([self.ours], search_corporations(affiliation, "RTT"))

    def test_lp_store_names_resolve_to_npc_corporations_without_esi(self):
        """LP store corporations are NPC corporations: a name kept for a
        history is the right id, and saves an ESI search."""
        # pylint: disable-next=import-outside-toplevel
        from industry.helpers import lp_corporation_ids

        with patch.object(lp_corporation_ids, "_queue_esi_lookup") as esi:
            found = lp_corporation_ids.corporation_ids(
                ["School of Applied Knowledge"]
            )

        self.assertEqual(
            {"school of applied knowledge": NPC_CORPORATION_ID}, found
        )
        esi.assert_not_called()


class UntrackedCorporationsAreNotPickedByNameTests(
    UntrackedCorporationFixture
):
    """Lookups that turn a typed name into one of our corporations, or pick
    a corporation to act on, skip untracked rows."""

    def test_campaign_entity_search_offers_tracked_corporations(self):
        # pylint: disable-next=import-outside-toplevel
        from campaigns.services.entities import _local_rows

        self.assertEqual([], list(_local_rows("corporation", "School")))
        self.assertEqual(
            [self.ours], list(_local_rows("corporation", "Rattini"))
        )

    def test_a_reported_structure_owner_is_never_an_untracked_corporation(
        self,
    ):
        """EveStructure.corporation is null for an owner we don't track."""
        # pylint: disable-next=import-outside-toplevel
        from structures.reported import _corporation

        self.assertIsNone(_corporation("Regiment Of Naga Association"))
        self.assertEqual(self.ours, _corporation("rattini tribe"))

    def test_dock_access_names_fall_through_untracked_corporations(self):
        # pylint: disable-next=import-outside-toplevel
        from structures.dock_access import resolve_dock_name

        self.assertIsNone(resolve_dock_name("School of Applied Knowledge"))
        self.assertEqual(98726134, resolve_dock_name("Rattini Tribe")["id"])

    def test_an_application_can_not_move_to_an_untracked_corporation(self):
        # pylint: disable-next=import-outside-toplevel
        from django.contrib.auth.models import Permission

        # pylint: disable-next=import-outside-toplevel
        from applications.models import EveCorporationApplication

        application = EveCorporationApplication.objects.create(
            user=self.user,
            corporation_id=98726134,
            description="Please",
        )
        self.user.user_permissions.add(
            Permission.objects.get(codename="change_evecorporationapplication")
        )

        response = self.client.post(
            "/api/applications/corporations/98726134/applications/"
            f"{application.id}/transfer",
            data={"corporation_id": NPC_CORPORATION_ID},
            content_type="application/json",
            **auth_headers(self.user),
        )

        self.assertEqual(404, response.status_code)
        application.refresh_from_db()
        self.assertEqual(98726134, application.corporation_id)

    def test_an_untracked_corporation_can_not_be_given_synced_features(self):
        """Exits, groups and an alliance override all need the sync that
        skips untracked corporations: the admin form refuses them."""
        # pylint: disable-next=import-outside-toplevel
        from django.core.exceptions import ValidationError

        for field, value in (
            ("track_exits", True),
            ("generate_corporation_groups", True),
            ("alliance_override_from", self.alliance),
        ):
            with self.subTest(field=field):
                corporation = EveCorporation.objects.get(pk=self.outside.pk)
                setattr(corporation, field, value)
                if field == "alliance_override_from":
                    corporation.alliance_override_to = self.alliance
                with self.assertRaises(ValidationError):
                    corporation.clean()
                corporation.tracked = True
                if field == "alliance_override_from":
                    continue  # same from and to: its own error
                corporation.clean()


class EveCorporationAdminTests(UntrackedCorporationFixture):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser(
            username="corp-admin", email="admin@example.com", password="x"
        )
        self.client.force_login(self.admin)

    def _listed(self, query=""):
        response = self.client.get(ADMIN_LIST + query)
        self.assertEqual(200, response.status_code)
        return {
            corporation.corporation_id
            for corporation in response.context["cl"].result_list
        }

    def test_list_shows_tracked_corporations_unless_filtered(self):
        self.assertEqual({98726134}, self._listed())
        self.assertEqual(
            {NPC_CORPORATION_ID, OUTSIDE_CORPORATION_ID},
            self._listed("?tracked=untracked"),
        )
        self.assertEqual(
            {98726134, NPC_CORPORATION_ID, OUTSIDE_CORPORATION_ID},
            self._listed("?tracked=all"),
        )
        self.assertEqual(
            {NPC_CORPORATION_ID},
            self._listed("?tracked=untracked&q=School"),
        )

    def test_an_untracked_corporation_page_still_opens(self):
        response = self.client.get(f"{ADMIN_LIST}{self.npc.pk}/change/")
        self.assertEqual(200, response.status_code)

    def test_autocomplete_offers_tracked_corporations_only(self):
        EveCorporation.objects.create(corporation_id=98000060, name="Naga Two")
        response = self.client.get(
            "/admin/autocomplete/",
            {
                "app_label": EveCorporationContract._meta.app_label,
                "model_name": EveCorporationContract._meta.model_name,
                "field_name": "corporation",
                "term": "Naga",
            },
        )

        self.assertEqual(200, response.status_code)
        self.assertEqual(
            ["Naga Two"], [row["text"] for row in response.json()["results"]]
        )


class BackfillCorporationHistoryNamesTests(TestCase):
    """The operator-run backfill: batches of ids from stored histories,
    stopped by downtime or a low ESI budget, never queued again by itself."""

    def setUp(self):
        super().setUp()
        self.batches = patch.object(
            character_tasks, "corporation_history_ids_without_a_name"
        ).start()
        self.store = patch.object(
            character_tasks,
            "store_corporation_names_answered",
            side_effect=lambda batch: (len(batch), max(batch)),
        ).start()
        self.downtime = patch.object(
            character_tasks, "get_esi_downtime_countdown", return_value=0
        ).start()
        self.available = patch.object(
            character_tasks, "esi_available", return_value=True
        ).start()
        self.sleep = patch.object(character_tasks.time, "sleep").start()
        self.requeue = patch.object(
            character_tasks.backfill_corporation_history_names, "apply_async"
        ).start()
        self.addCleanup(patch.stopall)

    def test_names_every_batch_in_id_order(self):
        self.batches.side_effect = [[1, 2], [3], []]

        totals = character_tasks.backfill_corporation_history_names(
            batch_size=2
        )

        self.assertEqual(
            {"batches": 2, "asked": 3, "named": 3, "stopped": "done"}, totals
        )
        self.assertEqual(
            [((), {"after": 0, "limit": 2}), ((), {"after": 2, "limit": 2})],
            [tuple(c) for c in self.batches.call_args_list[:2]],
        )
        self.sleep.assert_called_once()
        self.requeue.assert_not_called()

    def test_default_batches_are_a_thousand(self):
        self.batches.return_value = []
        character_tasks.backfill_corporation_history_names()
        self.batches.assert_called_once_with(after=0, limit=1000)

    def test_stops_at_downtime_without_requeueing(self):
        self.downtime.return_value = 300

        totals = character_tasks.backfill_corporation_history_names()

        self.assertEqual("downtime", totals["stopped"])
        self.batches.assert_not_called()
        self.requeue.assert_not_called()

    def test_stops_when_esi_is_unavailable_mid_run(self):
        self.batches.side_effect = [[1], [2]]
        self.available.side_effect = [True, False]

        totals = character_tasks.backfill_corporation_history_names()

        self.assertEqual(
            {
                "batches": 1,
                "asked": 1,
                "named": 1,
                "stopped": "esi_unavailable",
            },
            totals,
        )
        self.requeue.assert_not_called()

    def test_stops_after_max_batches(self):
        self.batches.side_effect = [[1], [2], [3]]

        totals = character_tasks.backfill_corporation_history_names(
            max_batches=2
        )

        self.assertEqual("max_batches", totals["stopped"])
        self.assertEqual(2, self.store.call_count)

    def test_stops_when_a_batch_gets_no_answer(self):
        """Nothing answered: the cursor stays, so a rerun asks again."""
        self.batches.side_effect = [[1, 2], [3]]
        self.store.side_effect = [(0, None)]

        totals = character_tasks.backfill_corporation_history_names()

        self.assertEqual(
            {"batches": 1, "asked": 0, "named": 0, "stopped": "no_answer"},
            totals,
        )
        self.batches.assert_called_once_with(after=0, limit=1000)
        self.requeue.assert_not_called()

    def test_command_queues_one_run_and_dry_run_queues_none(self):
        # pylint: disable-next=import-outside-toplevel
        from io import StringIO

        # pylint: disable-next=import-outside-toplevel
        from django.core.management import call_command

        command = (
            "eveonline.management.commands.backfill_corporation_history_names"
        )
        with patch(
            f"{command}.count_corporation_history_ids_without_a_name",
            return_value=2500,
        ), patch.object(
            character_tasks.backfill_corporation_history_names, "delay"
        ) as delay:
            out = StringIO()
            call_command(
                "backfill_corporation_history_names", "--dry-run", stdout=out
            )
            delay.assert_not_called()
            self.assertIn(
                "2500 corporation id(s) without a name: 3", out.getvalue()
            )

            call_command(
                "backfill_corporation_history_names", stdout=StringIO()
            )
            delay.assert_called_once_with(max_batches=100)


@override_settings(ALLOW_LIVE_ESI_IN_TESTS=True)
class BackfillCursorTests(TestCase):
    """The backfill moves past the ids ESI answered for, not the batch."""

    UNKNOWN = (98400001, 98400002)
    KNOWN = {98400003: "Third Corp", 98400004: "Fourth Corp"}

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        character = EveCharacter.objects.create(
            character_id=91000040, character_name="Cursor Pilot"
        )
        for record_id, corporation_id in enumerate(
            [*self.UNKNOWN, *self.KNOWN], start=1
        ):
            EveCharacterCorporationHistory.objects.create(
                character=character,
                record_id=record_id,
                corporation_id=corporation_id,
                start_date=timezone.now() - timedelta(days=record_id),
            )
        esi = patch(
            "eveonline.helpers.characters.corporation_history.esi_public"
        ).start()
        esi.return_value.resolve_universe_names.side_effect = self._resolve
        patch.object(
            character_tasks, "get_esi_downtime_countdown", return_value=0
        ).start()
        patch.object(character_tasks.time, "sleep").start()
        self.addCleanup(patch.stopall)

    def _resolve(self, ids):
        if any(i not in self.KNOWN for i in ids):
            return EsiResponse(response_code=404)
        return EsiResponse(
            response_code=200,
            data=[
                {"id": i, "name": self.KNOWN[i], "category": "corporation"}
                for i in ids
            ],
        )

    def test_a_batch_starting_with_two_404s_names_the_rest_next(self):
        """The 404 cap is spent on the two unknown ids at the start: the
        known ids after them are asked in the next batch, not skipped."""
        with patch(
            "eveonline.helpers.characters.corporation_history."
            "CORPORATION_NAMES_MAX_NOT_FOUND",
            3,
        ):
            totals = character_tasks.backfill_corporation_history_names()

        self.assertEqual(
            {"batches": 2, "asked": 4, "named": 2, "stopped": "done"}, totals
        )
        self.assertEqual(
            self.KNOWN,
            dict(
                EveCorporation.objects.filter(tracked=False).values_list(
                    "corporation_id", "name"
                )
            ),
        )

    def test_no_id_answered_stops_without_moving_on(self):
        with patch(
            "eveonline.helpers.characters.corporation_history."
            "CORPORATION_NAMES_MAX_NOT_FOUND",
            2,
        ):
            totals = character_tasks.backfill_corporation_history_names()

        self.assertEqual("no_answer", totals["stopped"])
        self.assertEqual(0, totals["named"])
        self.assertFalse(EveCorporation.objects.exists())


class UntrackedCorporationsInAllianceLoopsTests(UntrackedCorporationFixture):
    """An untracked row an admin gave one of our alliances is still never
    in an alliance loop, a projects sync or a Discord invite check."""

    @factory.django.mute_signals(signals.pre_save, signals.post_save)
    def setUp(self):
        super().setUp()
        # pylint: disable-next=import-outside-toplevel
        from discord.models import DiscordGuild

        guild = DiscordGuild.objects.create(guild_id=4242, name="Guild")
        EveCorporation.objects.filter(
            pk__in=[self.ours.pk, self.outside.pk]
        ).update(
            alliance=self.alliance,
            discord_invite_url="https://discord.gg/abc",
            discord_bot_status=EveCorporation.DISCORD_BOT_OK,
            discord_guild=guild,
        )

    def test_alliance_corporations_are_tracked_only(self):
        # pylint: disable-next=import-outside-toplevel
        from eveonline.helpers.alliances import (
            alliance_corporations,
            member_corporations,
        )

        for corporations in (member_corporations, alliance_corporations):
            with self.subTest(corporations=corporations.__name__):
                self.assertEqual(
                    [98726134],
                    list(
                        corporations().values_list("corporation_id", flat=True)
                    ),
                )

    def test_projects_sync_skips_an_untracked_corporation(self):
        # pylint: disable-next=import-outside-toplevel
        from eveonline.helpers.corporations import projects

        with patch.object(projects, "projects_scope_holder") as holder:
            self.assertEqual(
                "no_corporation",
                projects.sync_corporation_projects(OUTSIDE_CORPORATION_ID),
            )
        holder.assert_not_called()

    def test_discord_invite_checks_skip_untracked_corporations(self):
        # pylint: disable-next=import-outside-toplevel
        from eveonline.tasks import corporations as corporation_tasks

        with patch.object(
            corporation_tasks, "recheck_discord_invite"
        ) as recheck, patch.object(
            corporation_tasks, "refresh_bot_invite"
        ) as refresh:
            corporation_tasks.check_corporation_discord_invites()
            corporation_tasks.refresh_corporation_discord_bots()

        self.assertEqual(
            [98726134],
            [c.args[0].corporation_id for c in recheck.call_args_list],
        )
        self.assertEqual(
            [98726134],
            [c.args[0].corporation_id for c in refresh.call_args_list],
        )
