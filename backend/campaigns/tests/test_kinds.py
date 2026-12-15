"""Campaign kinds, parties, and structure theaters."""

from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from campaigns.models import (
    CampaignKind,
    CampaignParty,
    CampaignStructure,
    CampaignSystem,
    PartyKind,
    PartySide,
    StructureAffiliation,
    StructureSource,
    StructureStatus,
)
from campaigns.services import structures as structure_service
from campaigns.services.attribution import attribute_feed_killmail
from campaigns.tests.helpers import (
    KAMELA,
    auth_headers,
    enlist,
    make_campaign,
    make_feed_killmail,
)
from eveonline.models import EveAlliance, EveCorporation
from feed.models import FeedMonitoredSystem

FORTIZAR_TYPE_ID = 35833


class CampaignKindTests(TestCase):
    def test_new_campaigns_default_to_faction_warfare(self):
        campaign = make_campaign()
        self.assertEqual(campaign.kind, CampaignKind.FACTION_WARFARE)

    def test_strategic_campaign_can_skip_systems_at_create(self):
        campaign = make_campaign(
            kind=CampaignKind.STRATEGIC,
            slug="cva-war",
            short_code="CVA",
        )
        campaign.systems.all().delete()
        CampaignParty.objects.create(
            campaign=campaign,
            name="Curatores Veritatis Alliance",
            ticker="CVA",
            kind=PartyKind.ALLIANCE,
            side=PartySide.ENEMY,
            alliance_id=1354830081,
        )
        self.assertTrue(campaign.is_strategic)
        self.assertEqual(campaign.parties.count(), 1)


class StructureAttachTests(TestCase):
    def setUp(self):
        self.campaign = make_campaign(
            kind=CampaignKind.STRATEGIC,
            slug="cva-push",
            short_code="CVP",
        )
        # Start without systems so attach grows the theater.
        self.campaign.systems.all().delete()
        FeedMonitoredSystem.objects.filter(solar_system_id=KAMELA).delete()

    def test_attach_structure_adds_system_and_feed_monitor(self):
        FeedMonitoredSystem.objects.create(
            solar_system_id=KAMELA,
            name="Kamela",
            source=FeedMonitoredSystem.Source.FW_WARZONE,
            is_active=True,
        )
        structure = structure_service.attach_structure(
            self.campaign,
            name="WATERMELLON",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
            alliance_name="Curatores Veritatis Alliance",
            alliance_id=1354830081,
        )

        self.assertEqual(structure.status, StructureStatus.ANCHORED)
        self.assertEqual(structure.type_id, FORTIZAR_TYPE_ID)
        system = self.campaign.systems.get(solar_system_id=KAMELA)
        self.assertFalse(system.is_fw_objective)
        monitored = FeedMonitoredSystem.objects.get(solar_system_id=KAMELA)
        self.assertTrue(monitored.is_active)

    def test_attach_structure_stores_fitting_and_reinforce_hour(self):
        FeedMonitoredSystem.objects.create(
            solar_system_id=KAMELA,
            name="Kamela",
            source=FeedMonitoredSystem.Source.FW_WARZONE,
            is_active=True,
        )
        fit = "[Fortizar, WATERMELLON]\nStandup Ballistic Control System I"
        structure = structure_service.attach_structure(
            self.campaign,
            name="WATERMELLON",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
            fitting=fit,
            reinforce_hour=18,
        )

        self.assertEqual(structure.fitting, fit)
        self.assertEqual(structure.reinforce_hour, 18)
        self.assertEqual(structure.source, StructureSource.RECON)

    def test_attach_structure_resolves_owner_and_related_alliance(self):
        FeedMonitoredSystem.objects.create(
            solar_system_id=KAMELA,
            name="Kamela",
            source=FeedMonitoredSystem.Source.FW_WARZONE,
            is_active=True,
        )
        cva = EveAlliance.objects.create(
            alliance_id=1354830081,
            name="Curatores Veritatis Alliance",
            ticker="CVA",
        )
        alt = EveCorporation.objects.create(
            corporation_id=98451147,
            name="CVA Logistics Alts",
            alliance=cva,
        )
        structure = structure_service.attach_structure(
            self.campaign,
            name="WATERMELLON",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
            corporation_name=alt.name,
            related_alliance_name="Curatores Veritatis Alliance",
        )

        self.assertEqual(structure.corporation_id, alt.corporation_id)
        self.assertEqual(structure.corporation_name, alt.name)
        self.assertEqual(structure.alliance_id, cva.alliance_id)
        self.assertEqual(structure.related_alliance_id, cva.alliance_id)
        self.assertEqual(
            structure.related_alliance_name, "Curatores Veritatis Alliance"
        )

    def test_attach_structure_asks_esi_for_an_unknown_corps_alliance(self):
        with patch(
            "structures.reported.owner_alliance_name",
            return_value="Far Away Alliance",
        ) as lookup:
            structure = structure_service.attach_structure(
                self.campaign,
                name="Far Fort",
                structure_type="fortizar",
                system_name="Kamela",
                solar_system_id=KAMELA,
                corporation_name="Far Away Corp",
            )

        lookup.assert_called_once_with("Far Away Corp")
        self.assertEqual(structure.alliance_name, "Far Away Alliance")

    def test_structure_affiliation_from_parties(self):
        FeedMonitoredSystem.objects.create(
            solar_system_id=KAMELA,
            name="Kamela",
            source=FeedMonitoredSystem.Source.FW_WARZONE,
            is_active=True,
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            name="Curatores Veritatis Alliance",
            ticker="CVA",
            kind=PartyKind.ALLIANCE,
            side=PartySide.ENEMY,
            alliance_id=1354830081,
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            name="Friendly Holders",
            ticker="FRI",
            kind=PartyKind.ALLIANCE,
            side=PartySide.ALLY,
            alliance_id=99000001,
        )
        hostile = structure_service.attach_structure(
            self.campaign,
            name="WATERMELLON",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
            alliance_id=1354830081,
            related_alliance_id=1354830081,
        )
        friendly = structure_service.attach_structure(
            self.campaign,
            name="Our Fort",
            structure_type="astrahus",
            system_name="Kamela",
            solar_system_id=KAMELA,
            alliance_id=99000001,
        )
        neutral = structure_service.attach_structure(
            self.campaign,
            name="Random Den",
            structure_type="mercenary_den",
            system_name="Kamela",
            solar_system_id=KAMELA,
            alliance_id=99009999,
        )
        self.assertEqual(
            structure_service.structure_affiliation(hostile),
            StructureAffiliation.HOSTILE,
        )
        self.assertEqual(
            structure_service.structure_affiliation(friendly),
            StructureAffiliation.FRIENDLY,
        )
        self.assertEqual(
            structure_service.structure_affiliation(neutral),
            StructureAffiliation.NEUTRAL,
        )

    def test_attach_structure_rejects_invalid_reinforce_hour(self):
        with self.assertRaises(ValueError):
            structure_service.attach_structure(
                self.campaign,
                name="WATERMELLON",
                structure_type="fortizar",
                system_name="Kamela",
                solar_system_id=KAMELA,
                reinforce_hour=24,
            )

    def test_structure_killmail_is_flagged_and_marks_recon(self):
        structure_service.attach_structure(
            self.campaign,
            name="WATERMELLON",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
        )
        FeedMonitoredSystem.objects.get_or_create(
            solar_system_id=KAMELA,
            defaults={
                "name": "Kamela",
                "source": FeedMonitoredSystem.Source.CAMPAIGN,
                "is_active": True,
            },
        )
        character = enlist(self.campaign, "fc", 9001)[1]

        mail = make_feed_killmail(
            killmail_id=42,
            solar_system_id=KAMELA,
            victim_character_id=None,
            ship_type_id=FORTIZAR_TYPE_ID,
            attacker_ids=[character.character_id],
        )

        attributed = attribute_feed_killmail(mail)
        self.assertEqual(attributed, 1)

        campaign_mail = self.campaign.killmails.get(killmail_id=42)
        self.assertTrue(campaign_mail.is_structure)
        self.assertFalse(campaign_mail.is_capital)
        self.assertEqual(campaign_mail.outcome, "kill")

        recon = CampaignStructure.objects.get(campaign=self.campaign)
        self.assertEqual(recon.status, StructureStatus.DESTROYED)
        self.assertEqual(recon.source, StructureSource.KILLMAIL)

    def test_is_structure_type_catalog(self):
        self.assertTrue(structure_service.is_structure_type(FORTIZAR_TYPE_ID))
        self.assertFalse(structure_service.is_structure_type(22468))

    def test_faction_fortizar_killmail_closes_a_fortizar(self):
        """A 'Draccous' Fortizar reported to a campaign is attached as a
        fortizar; its killmail (ship type 47513) must close that row."""
        structure_service.attach_structure(
            self.campaign,
            name="Crossing the Rubicon",
            structure_type="fortizar",
            system_name="Kamela",
            solar_system_id=KAMELA,
        )
        FeedMonitoredSystem.objects.get_or_create(
            solar_system_id=KAMELA,
            defaults={
                "name": "Kamela",
                "source": FeedMonitoredSystem.Source.CAMPAIGN,
                "is_active": True,
            },
        )
        character = enlist(self.campaign, "fc", 9001)[1]
        mail = make_feed_killmail(
            killmail_id=43,
            solar_system_id=KAMELA,
            victim_character_id=None,
            ship_type_id=47513,
            attacker_ids=[character.character_id],
        )

        self.assertEqual(attribute_feed_killmail(mail), 1)
        self.assertTrue(
            self.campaign.killmails.get(killmail_id=43).is_structure
        )
        recon = CampaignStructure.objects.get(campaign=self.campaign)
        self.assertEqual(recon.status, StructureStatus.DESTROYED)

    def test_every_control_tower_is_a_starbase(self):
        # The starbase type itself, a faction large tower and a small one.
        for type_id in (20059, 27780, 16214):
            self.assertEqual(
                structure_service.structure_type_for_ship_type(type_id),
                "player_owned_starbase",
                type_id,
            )
            self.assertTrue(structure_service.is_structure_type(type_id))

    def test_any_control_tower_killmail_closes_a_starbase(self):
        """A starbase reported to a campaign is closed by the killmail of
        whatever tower it was (here a faction large tower, 27780)."""
        structure_service.attach_structure(
            self.campaign,
            name="Moon tower",
            structure_type="player_owned_starbase",
            system_name="Kamela",
            solar_system_id=KAMELA,
        )
        FeedMonitoredSystem.objects.get_or_create(
            solar_system_id=KAMELA,
            defaults={
                "name": "Kamela",
                "source": FeedMonitoredSystem.Source.CAMPAIGN,
                "is_active": True,
            },
        )
        character = enlist(self.campaign, "fc", 9001)[1]
        mail = make_feed_killmail(
            killmail_id=44,
            solar_system_id=KAMELA,
            victim_character_id=None,
            ship_type_id=27780,
            attacker_ids=[character.character_id],
        )

        self.assertEqual(attribute_feed_killmail(mail), 1)
        self.assertTrue(
            self.campaign.killmails.get(killmail_id=44).is_structure
        )
        recon = CampaignStructure.objects.get(campaign=self.campaign)
        self.assertEqual(recon.status, StructureStatus.DESTROYED)


class StructureScoutApiTests(TestCase):
    """POST /api/campaigns/{slug}/structures scout reports."""

    def setUp(self):
        self.client = Client()
        self.auth_headers = auth_headers
        self.campaign = make_campaign(
            kind=CampaignKind.STRATEGIC,
            slug="cva-recon",
            short_code="CVR",
        )
        FeedMonitoredSystem.objects.get_or_create(
            solar_system_id=KAMELA,
            defaults={
                "name": "Kamela",
                "source": FeedMonitoredSystem.Source.FW_WARZONE,
                "is_active": True,
            },
        )
        self.staff = User.objects.create(
            username="scout-staff", is_superuser=True
        )

    def test_scout_report_stores_fitting_and_reinforce_hour(self):
        fit = "[Fortizar, WATERMELLON]\nStandup Ballistic Control System I"
        response = self.client.post(
            f"/api/campaigns/{self.campaign.slug}/structures",
            data={
                "name": "WATERMELLON",
                "structure_type": "fortizar",
                "system_name": "Kamela",
                "corporation_name": "CVA Logistics",
                "alliance_name": "Curatores Veritatis Alliance",
                "fitting": fit,
                "reinforce_hour": 18,
            },
            content_type="application/json",
            **self.auth_headers(self.staff),
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["fitting"], fit)
        self.assertEqual(body["reinforce_hour"], 18)
        self.assertEqual(body["status"], "anchored")
        self.assertEqual(body["source"], "recon")

        recon = CampaignStructure.objects.get(campaign=self.campaign)
        self.assertEqual(recon.fitting, fit)
        self.assertEqual(recon.reinforce_hour, 18)

    def test_scout_report_with_timer_creates_reinforced_row(self):
        timer_at = (timezone.now() + timedelta(hours=12)).isoformat()
        response = self.client.post(
            f"/api/campaigns/{self.campaign.slug}/structures",
            data={
                "name": "WATERMELLON",
                "structure_type": "fortizar",
                "system_name": "Kamela",
                "fitting": "Standup Multirole Missile Launcher I",
                "reinforce_hour": 18,
                "timer_at": timer_at,
                "timer_state": "armor",
            },
            content_type="application/json",
            **self.auth_headers(self.staff),
        )
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body["status"], "reinforced")
        self.assertEqual(body["source"], "timer")
        self.assertIsNotNone(body["timer_id"])
        self.assertEqual(
            body["fitting"], "Standup Multirole Missile Launcher I"
        )
        self.assertEqual(body["reinforce_hour"], 18)


SOSALA = 30003070


class StructureOwnerCheckTests(TestCase):
    """A report whose owner is not an enemy needs the reporter's say-so."""

    # Outside the theater make_campaign starts with (Kamela).

    def setUp(self):
        self.client = Client()
        self.campaign = make_campaign(
            kind=CampaignKind.STRATEGIC,
            slug="owner-check",
            short_code="OWC",
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ENEMY,
            alliance_id=99003581,
            name="Fraternity.",
            ticker="FRT",
        )
        CampaignParty.objects.create(
            campaign=self.campaign,
            kind=PartyKind.ALLIANCE,
            side=PartySide.ALLY,
            alliance_id=99011223,
            name="Minmatar Fleet Alliance",
            ticker="FL33T",
        )
        FeedMonitoredSystem.objects.get_or_create(
            solar_system_id=SOSALA,
            defaults={
                "name": "Sosala",
                "source": FeedMonitoredSystem.Source.FW_WARZONE,
                "is_active": True,
            },
        )
        self.staff = User.objects.create(
            username="owner-check-staff", is_superuser=True
        )

    def _post(self, path: str, **data):
        return self.client.post(
            f"/api/campaigns/{self.campaign.slug}/structures{path}",
            data=data,
            content_type="application/json",
            **auth_headers(self.staff),
        )

    def _report(self, alliance_name: str, **extra):
        return self._post(
            "",
            name="Sosala - poke me im content",
            structure_type="metenox_moon_drill",
            system_name="Sosala",
            alliance_name=alliance_name,
            **extra,
        )

    def test_check_names_each_side(self):
        cases = {
            "Fraternity.": ("hostile", False),
            "Minmatar Fleet Alliance": ("friendly", True),
            "Sedition.": ("neutral", True),
            "": ("unknown", False),
        }
        for alliance_name, (side, needs_confirm) in cases.items():
            with self.subTest(alliance_name=alliance_name):
                response = self._post(
                    "/owner-check",
                    system_name="Sosala",
                    alliance_name=alliance_name,
                )
                self.assertEqual(response.status_code, 200, response.content)
                body = response.json()
                self.assertEqual(body["side"], side)
                self.assertEqual(body["needs_confirm"], needs_confirm)
                self.assertFalse(body["in_theater"])

    def test_no_enemies_means_nothing_to_warn_about(self):
        self.campaign.parties.filter(side=PartySide.ENEMY).delete()
        response = self._post(
            "/owner-check", system_name="Sosala", alliance_name="Sedition."
        )
        self.assertEqual(response.json()["side"], "unknown")
        self.assertFalse(response.json()["needs_confirm"])

    def test_neutral_report_is_refused_without_confirm(self):
        response = self._report("Sedition.")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(CampaignStructure.objects.exists())

    def test_confirmed_neutral_report_leaves_the_theater_alone(self):
        response = self._report("Sedition.", confirm_not_enemy=True)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(
            CampaignStructure.objects.filter(campaign=self.campaign).exists()
        )
        self.assertFalse(
            CampaignSystem.objects.filter(
                campaign=self.campaign, solar_system_id=SOSALA
            ).exists()
        )

    def test_enemy_report_grows_the_theater(self):
        response = self._report("Fraternity.")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(
            CampaignSystem.objects.filter(
                campaign=self.campaign, solar_system_id=SOSALA
            ).exists()
        )
        structure = CampaignStructure.objects.get(campaign=self.campaign)
        self.assertEqual(structure.alliance_id, 99003581)

    def test_check_is_refused_to_pilots_who_cannot_scout(self):
        pilot = User.objects.create(username="owner-check-pilot")
        response = self.client.post(
            f"/api/campaigns/{self.campaign.slug}/structures/owner-check",
            data={"system_name": "Sosala", "alliance_name": "Sedition."},
            content_type="application/json",
            **auth_headers(pilot),
        )
        self.assertEqual(response.status_code, 403)
