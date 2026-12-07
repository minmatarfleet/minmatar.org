# pylint: disable=protected-access
"""Admin index sections and the "managed on the site" banner (#3014)."""

from pathlib import Path

from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.test import Client, RequestFactory, SimpleTestCase, TestCase

from app.admin_standards import (
    INDEX_SECTIONS,
    SITE_PAGES,
    SitePageBannerMixin,
    apply_admin_standards,
    group_index,
    index_section,
    model_key,
    site_page,
)
from audit.models import AuditEntry
from campaigns.models import Campaign, CampaignKillmail
from eveonline.models import EveCharacter, EveCharacterAsset
from posts.models import EveTag

PAGES_DIR = (
    Path(__file__).resolve().parents[3] / "frontend" / "app" / "src" / "pages"
)


def entry(model=None, name=None):
    """One row of an admin index section, as get_app_list builds it."""
    if model is None:
        return {"name": name, "object_name": name.lower()}
    return {
        "model": model,
        "name": str(model._meta.verbose_name_plural).capitalize(),
        "object_name": model._meta.object_name,
    }


def section(name, *entries):
    return {"name": name, "app_label": name.lower(), "models": list(entries)}


class IndexSectionMappingTestCase(SimpleTestCase):
    def setUp(self):
        apply_admin_standards()

    def test_every_listed_model_is_registered(self):
        registered = {model_key(model) for model in admin.site._registry}
        labels = set(SITE_PAGES)
        for index_section_row in INDEX_SECTIONS:
            labels |= index_section_row[1]
        for label in sorted(labels):
            with self.subTest(model=label):
                self.assertIn(label, registered)

    def test_site_pages_exist_on_the_website(self):
        if not PAGES_DIR.is_dir():
            self.skipTest("frontend checkout not present")
        for label, page in SITE_PAGES.items():
            path = page[0]
            with self.subTest(model=label):
                stem = PAGES_DIR / path.strip("/")
                self.assertTrue(
                    stem.with_suffix(".astro").is_file()
                    or (stem / "index.astro").is_file(),
                    f"{label}: no page for {path}",
                )

    def test_site_page_models_get_the_banner(self):
        for label in SITE_PAGES:
            model = apps.get_model(label)
            with self.subTest(model=label):
                self.assertIsInstance(
                    admin.site._registry[model], SitePageBannerMixin
                )
                self.assertTrue(
                    site_page(model)["url"].endswith(SITE_PAGES[label][0])
                )
        self.assertIsNone(site_page(AuditEntry))

    def test_model_list_wins_over_app(self):
        self.assertEqual("Support", index_section(User))
        self.assertEqual("System", index_section(Group))
        self.assertEqual("Logs and history", index_section(AuditEntry))
        self.assertEqual("ESI mirrors", index_section(EveCharacterAsset))
        self.assertIsNone(index_section(Campaign))
        self.assertIsNone(index_section(None))

    def test_group_index_moves_models_into_sections(self):
        hub = entry(name="Tribes")
        app_list = [
            section(
                "Characters", entry(EveCharacter), entry(EveCharacterAsset)
            ),
            section("Experimental", entry(name="Products")),
            section("Campaigns", entry(Campaign), entry(CampaignKillmail)),
            section("System", entry(AuditEntry), entry(Group), hub),
        ]

        grouped = group_index(app_list, "/admin/")

        self.assertEqual(
            [
                "Support",
                "Campaigns",
                "Logs and history",
                "Rollups",
                "ESI mirrors",
                "System",
                "Experimental",
            ],
            [s["name"] for s in grouped],
        )
        by_name = {s["name"]: s for s in grouped}
        self.assertEqual(
            [EveCharacter], [m["model"] for m in by_name["Support"]["models"]]
        )
        self.assertEqual(
            [Campaign], [m["model"] for m in by_name["Campaigns"]["models"]]
        )
        self.assertEqual(
            [CampaignKillmail],
            [m["model"] for m in by_name["Rollups"]["models"]],
        )
        platform = by_name["System"]["models"]
        self.assertIn(hub, platform)
        self.assertIn(Group, [m.get("model") for m in platform])
        self.assertEqual(
            "/admin/#section-esi-mirrors", by_name["ESI mirrors"]["app_url"]
        )


class AdminIndexTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            username="root", is_staff=True, is_superuser=True
        )

    def test_index_leads_with_support_and_lists_each_model_once(self):
        request = RequestFactory().get("/admin/")
        request.user = self.user
        app_list = admin.site.get_app_list(request)

        names = [s["name"] for s in app_list]
        self.assertEqual("Support", names[0])
        for name in ("Logs and history", "Rollups", "ESI mirrors", "System"):
            self.assertIn(name, names)
        models = [
            m["model"] for s in app_list for m in s["models"] if "model" in m
        ]
        self.assertEqual(len(models), len(set(models)))
        support = {m.get("model") for m in app_list[0]["models"]}
        self.assertTrue({User, EveCharacter} <= support)

    def test_index_page_renders_the_sections(self):
        client = Client()
        client.force_login(self.user)
        response = client.get("/admin/")
        self.assertEqual(200, response.status_code)
        self.assertContains(response, "ESI mirrors")
        self.assertContains(response, "Logs and history")

    def test_app_index_is_not_regrouped(self):
        request = RequestFactory().get("/admin/campaigns/")
        request.user = self.user
        app_list = admin.site.get_app_list(request, app_label="campaigns")
        self.assertEqual(["campaigns"], [app["app_label"] for app in app_list])
        models = {m.get("model") for m in app_list[0]["models"]}
        self.assertIn(CampaignKillmail, models)

    def test_change_list_banner_links_to_the_site(self):
        client = Client()
        client.force_login(self.user)

        response = client.get("/admin/posts/evetag/")
        self.assertEqual(200, response.status_code)
        self.assertContains(response, "managed on the site now")
        self.assertContains(response, site_page(EveTag)["url"])

        response = client.get("/admin/audit/auditentry/")
        self.assertEqual(200, response.status_code)
        self.assertNotContains(response, "managed on the site now")
