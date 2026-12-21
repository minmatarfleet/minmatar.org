# pylint: disable=protected-access
"""House standards for the Django admin (issue #3014).

The admin is the break-glass tool for superusers and the Technology team, so
every registered model gets the same basics: list columns, search, filters,
bounded foreign key widgets, and view-only access for logs and rollups.
``apply_admin_standards`` runs once after ``admin.autodiscover`` (see
``app.admin_config``) and fills in whatever an admin did not choose itself, so
a new admin inherits the standard.  ``app.tests.test_admin_standards`` fails
when a model slips through.
"""

from django.contrib import admin
from django.db import models
from django.urls import NoReverseMatch, reverse

from app.links import site_url


def _labels(*labels):
    return frozenset(label.lower() for label in labels)


# Append-only logs and history.  Wrong data is fixed by re-syncing, not by a
# hand edit.
LOG_MODELS = _labels(
    # Audit and history
    "audit.AuditEntry",
    "fittings.ChangeRevision",
    "fittings.EveFittingHistory",
    "fittings.EveDoctrineHistory",
    "tribes.TribeGroupMembershipHistory",
    "tribes.TribeGroupMembershipCharacterHistory",
    "groups.UserCommunityStatusHistory",
    "esi_health.EsiMessage",
    "surveys.SurveyChangelogEntry",
    # Ledgers (the LP ledger stays editable: staff post manual credits)
    "buyback.BuybackLedgerEntry",
    "industry.IndustryLoyaltyPointPriceHistory",
    # Misc logs
    "referrals.ReferralClick",
    "notifications.NotificationDelivery",
)

# Rollups and snapshots that Celery rebuilds.
ROLLUP_MODELS = _labels(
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
)

# Copies of ESI and raw market data.
ESI_MIRROR_MODELS = _labels(
    "eveonline.EveCharacterAsset",
    "eveonline.EveCharacterSkill",
    "eveonline.EveCharacterContract",
    "eveonline.EveCharacterIndustryJob",
    "eveonline.EveCharacterBlueprint",
    "eveonline.EveCharacterClone",
    "eveonline.EveCharacterPlanet",
    "eveonline.EveCharacterFwLpPayout",
    "eveonline.EveCharacterWallet",
    "eveonline.EveCharacterWalletJournalEntry",
    "eveonline.EveCharacterWalletTransaction",
    "eveonline.EveCharacterMarketOrder",
    "eveonline.EveCorporationContract",
    "eveonline.EveCorporationIndustryJob",
    "eveonline.EveCorporationWalletJournalEntry",
    "eveonline.EveCorporationProject",
    "eveonline.EveCorporationBlueprint",
    # Raw market data
    "market.EveMarketItemOrder",
    "market.EveMarketItemTransaction",
    "market.EveMarketItemHistory",
    "market.EveMarketInferredSale",
    "market.EveMarketContract",
    "market.EveMarketContractError",
    "market.EveMarketOrderBookSync",
    "market.FittingBuyJitaCheck",
    # ESI ledger readings for mining fleets
    "fleets.EveFleetMiningSegment",
)

# Logs, ledgers, Celery-rebuilt rollups, ESI mirrors and raw market data are
# view-only.
READ_ONLY_MODELS = LOG_MODELS | ROLLUP_MODELS | ESI_MIRROR_MODELS

# Tables that run to millions of rows in production: no COUNT(*) on the list.
LARGE_TABLES = _labels(
    "market.EveMarketItemOrder",
    "market.EveMarketItemTransaction",
    "market.EveMarketItemHistory",
    "market.EveMarketInferredSale",
    "eveonline.EveCharacterAsset",
    "eveonline.EveCharacterSkill",
    "eveonline.EveCharacterBlueprint",
    "eveonline.EveCorporationWalletJournalEntry",
    "eveonline.EveCharacterWalletJournalEntry",
    "eveonline.EveCharacterWalletTransaction",
    "eveonline.EveCharacterMarketOrder",
    "campaigns.CampaignKillmailParticipant",
    "campaigns.CampaignKillmail",
    "notifications.NotificationDelivery",
    "audit.AuditEntry",
)

# Foreign keys to these models must not render as a <select> over every row.
LARGE_FK_TARGETS = _labels(
    "auth.User",
    "eveonline.EveCharacter",
    "eveonline.EvePlayer",
    "eveonline.EveCorporation",
    "fittings.EveFitting",
    "fittings.EveDoctrine",
    "campaigns.Campaign",
    "fleets.EveFleet",
    "industry.IndustryOrder",
    "discord.DiscordUser",
    "posts.EvePost",
    "eveuniverse.EveType",
    "eveuniverse.EveGroup",
    "eveuniverse.EvePlanet",
    "eveuniverse.EveMoon",
    "eveuniverse.EveSolarSystem",
    "eveuniverse.EveConstellation",
    "eveuniverse.EveRegion",
)

# Internals hidden from staff who are not superusers.
SUPERUSER_ONLY_APPS = frozenset({"eveuniverse", "django_celery_beat"})

# Admin index sections.  The app admins already build domain sections
# (Characters, Alliance, Supply, ...).  These sections cut across apps: the
# lookups a support case needs go to the top, and logs, rollups, ESI
# mirrors, integrations and platform plumbing go to the bottom, whichever
# app the model lives in.  A model listed here wins over its app.
SUPPORT_MODELS = _labels(
    "auth.User",
    "eveonline.EvePlayer",
    "eveonline.EveCharacter",
    "discord.DiscordUser",
    "groups.UserCommunityStatus",
    "tribes.TribeGroupMembership",
    "applications.EveCorporationApplication",
    "timezones.PilotTimezone",
)
INTEGRATION_MODELS = _labels(
    "tribes.TribeExternalGuild",
    "tribes.TribeExternalGuildSeat",
)
INTEGRATION_APPS = frozenset({"discord", "reddit", "agent_access", "voice"})
PLATFORM_MODELS = _labels("groups.PilotFeature", "esi_health.ScopeRollout")
PLATFORM_APPS = frozenset({"auth", "django_celery_beat", "eveuniverse"})

SUPPORT_SECTION = "Support"
# Named like the System section the app admins already build, because the
# onboarding, tribes, help ticket, industry, freight and fittings admins patch
# ``get_app_list`` in their own ``ready()``, after this layer, and look up
# their sections by name.
PLATFORM_SECTION = "System"
# (name, models, apps), in index order.  Support leads; the rest follow the
# domain sections.
INDEX_SECTIONS = (
    (SUPPORT_SECTION, SUPPORT_MODELS, frozenset()),
    ("Logs and history", LOG_MODELS, frozenset()),
    ("Rollups", ROLLUP_MODELS, frozenset()),
    ("ESI mirrors", ESI_MIRROR_MODELS, frozenset()),
    ("Integrations", INTEGRATION_MODELS, INTEGRATION_APPS),
    (PLATFORM_SECTION, PLATFORM_MODELS, PLATFORM_APPS),
)
# What is left of these app-built sections joins the platform section.
MERGED_INTO_PLATFORM = frozenset({"System"})
# App-built sections that stay at the very bottom.
TRAILING_SECTIONS = frozenset({"Experimental"})


def _pages(path, name, *labels):
    return {label.lower(): (path, name) for label in labels}


# Models whose everyday page now lives on my.minmatar.org (the admin to site
# moves, #2989 to #3013).  Their change list shows a banner that links there;
# the admin stays as the break-glass tool.
SITE_PAGES = {
    **_pages(
        "/campaigns/",
        "Campaigns (each campaign's Settings page)",
        "campaigns.Campaign",
        "campaigns.CampaignSystem",
        "campaigns.CampaignParty",
        "campaigns.CampaignStructure",
        "campaigns.CampaignFitting",
        "campaigns.CampaignDailyOrder",
    ),
    **_pages(
        "/campaigns/event-codes/",
        "FW payout event codes",
        "eveonline.FwPayoutEventCode",
    ),
    **_pages(
        "/learning/manage/",
        "Manage learning",
        "learning.Learning",
        "learning.Certificate",
        "learning.UserCertificateAward",
        "eveonline.EveSkillset",
        "onboarding.OnboardingProgram",
    ),
    **_pages(
        "/surveys/",
        "Surveys (each survey's Edit page)",
        "surveys.SurveyCampaign",
    ),
    **_pages(
        "/industry/loyalty/settings/",
        "LP desk settings",
        "industry.IndustryLoyaltyPoint",
        "industry.IndustryLoyaltyPointAccount",
        "industry.IndustryLoyaltyPointContact",
    ),
    **_pages(
        "/market/ops/hubs/",
        "Market hubs",
        "market.EveMarketItemExpectation",
        "market.EveMarketFittingExpectation",
        "market.EveMarketContractExpectation",
    ),
    **_pages(
        "/industry/orders/",
        "Industry orders (Manage on each order)",
        "industry.IndustryOrder",
    ),
    **_pages("/ships/fittings/", "Fittings", "fittings.EveFitting"),
    **_pages("/ships/doctrines/list/", "Doctrines", "fittings.EveDoctrine"),
    **_pages(
        "/ships/doctrines/review/",
        "Doctrine and fitting review",
        "fittings.EveFittingChangeRequest",
        "fittings.EveDoctrineChangeRequest",
    ),
    **_pages("/alliance/propaganda/tags/", "Post tags", "posts.EveTag"),
    **_pages(
        "/alliance/reddit-review/",
        "Reddit review",
        "reddit.RedditPostTemplate",
        "reddit.RedditPostChangeRequest",
    ),
    **_pages(
        "/creators/manage/",
        "Manage creators",
        "creators.CreatorAccount",
        "creators.CreatorItem",
    ),
    **_pages(
        "/alliance/health/",
        "Alliance Health",
        "groups.UserCommunityStatus",
        "timezones.TimezoneRole",
    ),
    **_pages(
        "/alliance/tribes/",
        "Tribes",
        "tribes.Tribe",
        "tribes.TribeGroup",
        "tribes.TribeGroupRequirement",
        "tribes.TribeGroupRank",
        "tribes.TribeExternalGuild",
    ),
    **_pages(
        "/alliance/affiliation-types/",
        "Affiliation types",
        "groups.AffiliationType",
        "groups.EveCorporationGroup",
    ),
    **_pages(
        "/ships/srp/programs/",
        "SRP programs",
        "srp.ShipReimbursementProgram",
    ),
    **_pages(
        "/market/buyback/settings/",
        "Buyback settings",
        "buyback.EveBuybackSettings",
        "buyback.BuybackAcceptedItem",
    ),
    **_pages(
        "/market/freight/routes/",
        "Freight routes",
        "freight.EveFreightRoute",
    ),
    **_pages(
        "/intel/timers/manage/",
        "Structure timers and pings",
        "structures.EveStructureTimer",
        "structures.EveStructurePing",
    ),
    **_pages(
        "/fleets/npsi-sources/", "NPSI sources", "fleets.NpsiEventSource"
    ),
    **_pages(
        "/alliance/help-tickets/",
        "Help tickets",
        "help_tickets.HelpRequestCategory",
        "help_tickets.HelpTicketPanel",
    ),
}

SEARCH_NAME_FIELDS = ("name", "title", "username", "slug", "ticker", "code")
SKIP_LIST_FIELD_TYPES = (
    models.TextField,
    models.JSONField,
    models.BinaryField,
)


class ReadOnlyAdminMixin:
    """View-only admin: no add, change or delete."""

    def has_add_permission(self, request, *args, **kwargs):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class SuperuserOnlyAdminMixin:
    """Hide the model (and its app block) from non-superusers.

    ``has_view_or_change_permission`` is view OR change, so denying view alone
    still lets a staff user with the model permission open the change form.
    """

    def has_module_permission(self, request):
        return request.user.is_superuser and super().has_module_permission(
            request
        )

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_view_permission(
            request, obj
        )

    def has_add_permission(self, request, *args, **kwargs):
        return request.user.is_superuser and super().has_add_permission(
            request, *args, **kwargs
        )

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(
            request, obj
        )

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(
            request, obj
        )


class SitePageBannerMixin:
    """Change list banner pointing at the site page that now owns the model."""

    def changelist_view(self, request, extra_context=None):
        page = site_page(self.model)
        if page:
            extra_context = {**(extra_context or {}), "site_page": page}
        return super().changelist_view(request, extra_context)


def model_key(model):
    return model._meta.label_lower


def _concrete_fields(model):
    return [f for f in model._meta.concrete_fields if not f.primary_key]


def site_page(model):
    """The site page that owns ``model`` ({"url", "name"}), or None."""
    page = SITE_PAGES.get(model_key(model))
    if page is None:
        return None
    path, name = page
    return {"url": site_url(path), "name": name}


def index_section(model):
    """The cross-app index section of ``model``, or None to keep its own."""
    if model is None:
        return None
    key = model_key(model)
    for entry in INDEX_SECTIONS:
        if key in entry[1]:
            return entry[0]
    for entry in INDEX_SECTIONS:
        if model._meta.app_label in entry[2]:
            return entry[0]
    return None


def _section(name, entries, index_url):
    slug = name.lower().replace(" ", "-")
    return {
        "name": name,
        "app_label": f"section-{slug}",
        "app_url": f"{index_url}#section-{slug}",
        "has_module_perms": True,
        "models": sorted(entries, key=lambda entry: str(entry["name"])),
    }


def group_index(app_list, index_url="/admin/"):
    """Regroup the index: Support first, the app-built domain sections, then
    logs, rollups, ESI mirrors, integrations and System (platform)."""
    buckets = {entry[0]: [] for entry in INDEX_SECTIONS}
    kept, trailing = [], []
    for app in app_list:
        rest = []
        for entry in app["models"]:
            name = index_section(entry.get("model"))
            if name:
                buckets[name].append(entry)
            else:
                rest.append(entry)
        if app["name"] in MERGED_INTO_PLATFORM:
            buckets[PLATFORM_SECTION].extend(rest)
        elif rest:
            target = trailing if app["name"] in TRAILING_SECTIONS else kept
            target.append({**app, "models": rest})
    sections = [
        _section(name, entries, index_url)
        for name, entries in buckets.items()
        if entries
    ]
    support = [s for s in sections if s["name"] == SUPPORT_SECTION]
    others = [s for s in sections if s["name"] != SUPPORT_SECTION]
    return support + kept + others + trailing


def install_index_sections(site):
    """Wrap ``site.get_app_list`` (after every app's own patch) so the index
    and the sidebar show the sections.  An app index page is unchanged."""
    if getattr(site, "_index_sections_installed", False):
        return
    previous = site.get_app_list

    def get_app_list(request, app_label=None):
        app_list = previous(request, app_label)
        if app_label:
            return app_list
        try:
            index_url = reverse(f"{site.name}:index")
        except NoReverseMatch:
            index_url = "/admin/"
        return group_index(app_list, index_url)

    site.get_app_list = get_app_list
    site._index_sections_installed = True


def default_list_display(model):
    """`__str__` plus up to four short scalar columns."""
    columns = []
    for field in _concrete_fields(model):
        if isinstance(field, SKIP_LIST_FIELD_TYPES):
            continue
        if field.name == "password":
            continue
        columns.append(field.name)
        if len(columns) == 4:
            break
    return ("__str__", *columns)


def default_search_fields(model):
    """Name-like text columns, else the user/character FK, else the id."""
    fields = []
    concrete = {f.name: f for f in model._meta.concrete_fields}
    for name in SEARCH_NAME_FIELDS:
        field = concrete.get(name)
        if isinstance(field, (models.CharField, models.SlugField)):
            fields.append(name)
    if not fields:
        for field in _concrete_fields(model):
            if (
                isinstance(field, models.CharField)
                and not field.choices
                and len(fields) < 2
            ):
                fields.append(field.name)
    relation = concrete.get("user")
    if relation is not None and relation.is_relation:
        fields.append("user__username")
    relation = concrete.get("character")
    if relation is not None and relation.is_relation:
        fields.append("character__character_name")
    return tuple(fields) or ("id",)


def default_list_filter(model):
    filters = []
    for field in _concrete_fields(model):
        if isinstance(field, models.BooleanField) or (
            field.choices and not field.is_relation
        ):
            filters.append(field.name)
        if len(filters) == 3:
            break
    for field in _concrete_fields(model):
        if isinstance(field, models.DateTimeField):
            filters.append(field.name)
            break
    return tuple(filters)


def unbounded_fk_fields(opts):
    """Editable FK/M2M fields to large models that render as full selects."""
    bounded = (
        set(opts.raw_id_fields or ())
        | set(opts.autocomplete_fields or ())
        | set(opts.readonly_fields or ())
        | set(opts.exclude or ())
        | set(opts.filter_horizontal or ())
        | set(opts.filter_vertical or ())
    )
    found = []
    model = opts.model
    for field in list(model._meta.concrete_fields) + list(
        model._meta.many_to_many
    ):
        if not field.is_relation or not field.editable:
            continue
        if field.name in bounded or field.auto_created:
            continue
        target = field.related_model
        if target is None or model_key(target) not in LARGE_FK_TARGETS:
            continue
        found.append(field.name)
    return found


def _bound_relations(opts):
    """Switch large FK widgets to raw id inputs (in place)."""
    extra = unbounded_fk_fields(opts)
    if extra:
        opts.raw_id_fields = tuple(
            dict.fromkeys((*(opts.raw_id_fields or ()), *extra))
        )


def _mix_in(model_admin, mixin):
    if not isinstance(model_admin, mixin):
        model_admin.__class__ = type(
            model_admin.__class__.__name__,
            (mixin, model_admin.__class__),
            {},
        )


def _standardise(model, model_admin):
    key = model_key(model)

    if key in READ_ONLY_MODELS:
        _mix_in(model_admin, ReadOnlyAdminMixin)
    if model._meta.app_label in SUPERUSER_ONLY_APPS:
        _mix_in(model_admin, SuperuserOnlyAdminMixin)
    if key in SITE_PAGES:
        _mix_in(model_admin, SitePageBannerMixin)

    if tuple(model_admin.list_display) == ("__str__",):
        model_admin.list_display = default_list_display(model)
    if not model_admin.search_fields:
        model_admin.search_fields = default_search_fields(model)
    if not model_admin.list_filter and not model_admin.date_hierarchy:
        model_admin.list_filter = default_list_filter(model)

    if key in LARGE_TABLES:
        model_admin.show_full_result_count = False
        if not model_admin.list_select_related:
            model_admin.list_select_related = True

    _bound_relations(model_admin)
    for inline_class in model_admin.inlines or ():
        _bound_relations(inline_class)


def apply_admin_standards(site=None):
    """Idempotent: fill in the house defaults on every registered admin."""
    site = site or admin.site
    for model, model_admin in list(
        site._registry.items()
    ):  # pylint: disable=protected-access
        _standardise(model, model_admin)
    install_index_sections(site)
