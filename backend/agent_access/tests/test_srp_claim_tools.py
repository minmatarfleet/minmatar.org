"""An SRP request filled in by an assistant and sent by the pilot (#3850)."""

from datetime import timedelta
from unittest import mock

from django.utils import timezone
from eveuniverse.models import EveCategory, EveGroup, EveType

from agent_access.tests.test_order_tools import PilotApprovesCase
from feed.models import FeedKillmail
from fleets.models import EveFleetInstance
from groups.helpers.feature_access import clear_feature_cache
from manage_hub.models import AssistantRequest
from onboarding.models import (
    OnboardingProgram,
    OnboardingProgramType,
    UserOnboardingAcknowledgment,
)
from onboarding.seed import ensure_onboarding_programs
from srp.models import (
    EveFleetShipReimbursement,
    ShipReimbursementProgram,
    ShipReimbursementProgramAmount,
)
from users.helpers import add_user_permission

GUARDIAN = 11987
LINK = "https://esi.evetech.net/killmails/1/9c92aa157f138da9b5a64abbd8225893"
CLAIM = {
    "action": "claim",
    "killmail_link": LINK,
    "what_happened": "Primaried on the gate",
}


class ClaimSrpTest(PilotApprovesCase):
    def setUp(self):
        super().setUp()
        ensure_onboarding_programs()
        program = OnboardingProgram.objects.get(pk=OnboardingProgramType.SRP)
        self.read = UserOnboardingAcknowledgment.objects.create(
            user=self.pilot,
            program=program,
            acknowledged_version=program.version,
        )
        add_user_permission(self.pilot, "add_evefleetshipreimbursement")
        clear_feature_cache()
        category = EveCategory.objects.create(id=6, name="Ship", published=1)
        group = EveGroup.objects.create(
            id=832, name="Logistics", eve_category=category, published=True
        )
        EveType.objects.create(
            id=GUARDIAN, name="Guardian", eve_group=group, published=True
        )
        self.program = ShipReimbursementProgram.objects.create(
            eve_type_id=GUARDIAN
        )
        self.pays(300_000_000)
        self.lost_at = timezone.now() - timedelta(hours=3)
        self.loss = self.lose(self.main.character_id)

    def pays(self, isk):
        ShipReimbursementProgramAmount.objects.create(
            program=self.program, srp_value=isk
        )

    def lose(self, character_id, killmail_id=1):
        return FeedKillmail.objects.create(
            killmail_id=killmail_id,
            hash=LINK.rsplit("/", 1)[1],
            killmail_time=self.lost_at,
            solar_system_id=30002537,
            raw_killmail={
                "victim": {
                    "character_id": character_id,
                    "ship_type_id": GUARDIAN,
                    "items": [],
                }
            },
        )

    def refused(self, because, **args):
        result = self.result("claim_srp", **{**CLAIM, **args})[1]
        self.assertTrue(result["isError"], result)
        self.assertIn(because, result["content"][0]["text"])
        self.assertFalse(AssistantRequest.objects.exists())

    def test_nothing_is_claimed_until_the_pilot_approves(self):
        request = self.filed("claim_srp", corporation_ship=True, **CLAIM)
        self.assertFalse(EveFleetShipReimbursement.objects.exists())
        [change] = request.changes.all()
        for words in ("300,000,000 ISK", "Primaried on", "the corporation"):
            self.assertIn(words, change.new)
        self.approved(request)
        claim = EveFleetShipReimbursement.objects.get()
        self.assertEqual("pending", claim.status)
        self.assertEqual(self.pilot, claim.user)
        self.assertEqual("Primaried on the gate", claim.comments)
        self.assertTrue(claim.is_corp_ship)
        self.assertIsNone(claim.fleet)

    def test_nobody_else_can_approve_it(self):
        request = self.filed("claim_srp", **CLAIM)
        self.approve(request, self.member("other"))
        self.assertFalse(EveFleetShipReimbursement.objects.exists())

    def test_a_fleet_loss_names_its_fleet(self):
        fleet = self.fleet(self.pilot, start_time=self.lost_at)
        request = self.filed(
            "claim_srp", fleet_id=fleet.pk, category="logistics", **CLAIM
        )
        self.approved(request)
        claim = EveFleetShipReimbursement.objects.get()
        self.assertEqual(fleet, claim.fleet)
        self.assertEqual("logistics", claim.category)

    def test_a_fleet_that_was_over_does_not_cover_it(self):
        fleet = self.fleet(self.pilot)
        EveFleetInstance.objects.create(id=5, eve_fleet=fleet)
        EveFleetInstance.objects.filter(pk=5).update(
            start_time=self.lost_at - timedelta(days=2),
            end_time=self.lost_at - timedelta(days=1),
        )
        self.refused("This fleet doesn't cover it", fleet_id=fleet.pk)

    def test_a_private_fleet_is_not_found(self):
        fleet = self.fleet(self.pilot)
        with mock.patch(
            "agent_access.site_calls.private_fleet", return_value=True
        ):
            self.refused("Not found", fleet_id=fleet.pk)
        self.refused("Not found", fleet_id=fleet.pk + 99)

    def test_a_loss_is_claimed_once(self):
        self.approved(self.filed("claim_srp", **CLAIM))
        AssistantRequest.objects.all().delete()
        self.refused("has an SRP request already")

    def test_what_srp_does_not_pay_is_refused_before_it_is_filed(self):
        self.refused("what_happened", what_happened="  ")
        self.refused("Killmail link not valid", killmail_link="my loss")
        FeedKillmail.objects.update(
            killmail_time=timezone.now() - timedelta(days=8)
        )
        self.refused("within 7 days")
        FeedKillmail.objects.update(killmail_time=self.lost_at)
        self.program.delete()
        self.refused("doesn't cover a Guardian")

    def test_someone_elses_loss_is_refused(self):
        self.character(self.member("other"), 9100)
        self.loss.delete()
        self.lose(9100)
        self.refused("does not belong to user")

    def test_who_may_not_ask_on_the_site_may_not_here(self):
        with mock.patch(
            "agent_access.srp_claim_tools.can_use_feature", return_value=False
        ):
            self.refused("doesn't let you ask for SRP")
        self.read.delete()
        self.refused("onboarding")

    def test_an_amount_that_moved_is_not_claimed(self):
        request = self.filed("claim_srp", **CLAIM)
        self.pays(100_000_000)
        self.assertEqual(409, self.approve(request).status_code)
        self.assertFalse(EveFleetShipReimbursement.objects.exists())
