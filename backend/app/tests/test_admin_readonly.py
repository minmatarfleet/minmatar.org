"""Logs, ledgers, rollups and ESI mirrors are view-only in the admin (#3014).

The LP ledger stays editable: its admin is how manual LP credits are added.
"""

from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

READ_ONLY = (
    "audit.AuditEntry",
    "fittings.EveFittingHistory",
    "fittings.EveDoctrineHistory",
    "tribes.TribeGroupMembershipHistory",
    "tribes.TribeGroupMembershipCharacterHistory",
    "groups.UserCommunityStatusHistory",
    "surveys.SurveyChangelogEntry",
    "buyback.BuybackLedgerEntry",
    "industry.IndustryLoyaltyPointPriceHistory",
    "alliance.AllianceHealthSnapshot",
    "buyback.BuybackHangarSnapshot",
    "campaigns.CampaignSystemSnapshot",
    "campaigns.CampaignAdvantageReading",
    "campaigns.CampaignAdvantageState",
    "campaigns.CampaignParticipantDay",
    "campaigns.CampaignParticipantStat",
    "campaigns.CampaignKillmail",
    "campaigns.CampaignKillmailParticipant",
    "campaigns.CampaignSiteCompletion",
    "campaigns.CampaignComplexCompletion",
    "campaigns.CampaignEvent",
    "surveys.SurveyQuestionAggregate",
    "capabilities.SdeSnapshot",
    "capabilities.FittingRequirementSet",
    "capabilities.CharacterFittingReadiness",
    "capabilities.CharacterCapability",
    "eveonline.EveCharacterFwLpPayout",
    "eveonline.EveCharacterAsset",
    "eveonline.EveCharacterSkill",
    "eveonline.EveCharacterContract",
    "eveonline.EveCharacterIndustryJob",
    "eveonline.EveCharacterBlueprint",
    "eveonline.EveCharacterClone",
    "eveonline.EveCharacterPlanet",
    "eveonline.EveCorporationContract",
    "eveonline.EveCorporationIndustryJob",
    "eveonline.EveCorporationWalletJournalEntry",
    "eveonline.EveCorporationProject",
    "eveonline.EveCorporationBlueprint",
    "market.EveMarketItemOrder",
    "market.EveMarketItemTransaction",
    "market.EveMarketItemHistory",
    "market.EveMarketInferredSale",
    "market.EveMarketContract",
    "market.EveMarketContractError",
    "market.EveMarketOrderBookSync",
    "market.FittingBuyJitaCheck",
    "referrals.ReferralClick",
    "notifications.NotificationDelivery",
)


class ReadOnlyAdminTest(TestCase):
    def test_logs_and_rollups_refuse_add_change_and_delete(self):
        request = RequestFactory().get("/admin/")
        request.user = User(username="root", is_superuser=True, is_staff=True)
        for label in READ_ONLY:
            with self.subTest(label):
                model = apps.get_model(label)
                model_admin = admin.site.get_model_admin(model)
                self.assertFalse(model_admin.has_add_permission(request))
                self.assertFalse(model_admin.has_change_permission(request))
                self.assertFalse(model_admin.has_delete_permission(request))
                self.assertTrue(model_admin.has_view_permission(request))
