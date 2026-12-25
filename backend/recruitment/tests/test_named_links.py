"""Named quiz links on Corporation applications > Links (#3838)."""

from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from app.test import TestCase
from applications.models import EveCorporationApplication
from eveonline.models import EveCharacter, EveCorporation, EvePlayer
from recruitment.models import QuizResult, ScoutOutreach, ScoutOutreachClick

URL = "/api/recruitment/links"


class NamedLinksTestCase(TestCase):
    def setUp(self):
        super().setUp()
        # The bot's own link comes with the migrations.
        ScoutOutreach.objects.all().delete()
        self.client = Client()
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}
        main = EveCharacter.objects.create(
            character_id=5001, character_name="Mira Tash", user=self.user
        )
        EvePlayer.objects.update_or_create(
            user=self.user, defaults={"primary_character": main}
        )

    def grant(self):
        # What every alliance pilot's group holds.
        self.user.user_permissions.add(
            Permission.objects.get(codename="change_evecorporationapplication")
        )

    def send(self, method, path="", **payload):
        return getattr(self.client, method)(
            f"{URL}{path}",
            payload,
            content_type="application/json",
            **self.auth,
        )

    def names(self):
        rows = self.client.get(URL, **self.auth).json()
        return [row["name"] for row in rows]

    def test_only_pilots_who_see_applications_may_use_links(self):
        ScoutOutreach.objects.create(
            code="abc234", surface="other", name="Ours"
        )
        self.assertEqual(401, self.client.get(URL).status_code)
        self.assertEqual(403, self.client.get(URL, **self.auth).status_code)
        made = self.send("post", place="eve", name="Mine")
        self.assertEqual(403, made.status_code)
        renamed = self.send("patch", "/abc234", name="Mine")
        self.assertEqual(403, renamed.status_code)
        self.assertEqual("Ours", ScoutOutreach.objects.get().name)

    def test_a_pilot_makes_a_link(self):
        self.grant()
        response = self.send("post", place="pilot", name="  Jorn   Vask ")
        self.assertEqual(200, response.status_code, response.content)
        link = response.json()
        self.assertRegex(
            link["url"], rf"^https://my\.minmatar\.org/go/{link['code']}/quiz$"
        )
        self.assertEqual("Jorn Vask", link["name"])
        self.assertEqual("pilot", link["place"])
        self.assertEqual("Mira Tash", link["made_by"])
        self.assertEqual(0, link["opened"])
        self.assertEqual([], link["matched"])
        self.assertEqual(self.user, ScoutOutreach.objects.get().created_by)

    def test_a_link_needs_a_name_that_fits_and_a_known_place(self):
        self.grant()
        for name in ("", "   ", "x" * 101):
            response = self.send("post", place="eve", name=name)
            self.assertEqual(400, response.status_code, name)
        self.assertEqual(
            422, self.send("post", place="moon", name="x").status_code
        )
        self.assertFalse(ScoutOutreach.objects.exists())

    def test_a_taken_code_is_tried_again(self):
        self.grant()
        ScoutOutreach.objects.create(
            code="abc234", surface="other", name="First"
        )
        with patch(
            "recruitment.named_links.new_code",
            side_effect=["abc234", "def567"],
        ):
            response = self.send("post", place="eve", name="Second")
        self.assertEqual("def567", response.json()["code"])

    def test_renaming_keeps_the_address(self):
        self.grant()
        ScoutOutreach.objects.create(
            code="abc234", surface="other", name="Old"
        )
        response = self.send("patch", "/abc234", name=" New ")
        self.assertEqual(200, response.status_code, response.content)
        self.assertEqual("New", response.json()["name"])
        self.assertEqual("abc234", response.json()["code"])
        self.assertIsNone(response.json()["made_by"])
        self.assertEqual(
            400, self.send("patch", "/abc234", name=" ").status_code
        )
        self.assertEqual(
            404, self.send("patch", "/zzz999", name="New").status_code
        )
        self.assertEqual("New", ScoutOutreach.objects.get().name)

    def test_scout_replies_are_left_out(self):
        self.grant()
        ScoutOutreach.objects.create(
            code="abc234",
            surface="evejobs",
            thread_url="https://a.example/1",
            prospect="u/newbro",
        )
        self.assertEqual([], self.names())
        self.assertEqual(
            404, self.send("patch", "/abc234", name="New").status_code
        )

    def test_what_came_of_a_link(self):
        self.grant()
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Miner"
        )
        link = ScoutOutreach.objects.create(
            code="abc234", surface="eve", name="Post", created_by=self.user
        )
        for visitor in ("a", "a", "b"):
            ScoutOutreachClick.objects.create(
                outreach=link, target="quiz", visitor=visitor
            )
        QuizResult.objects.create(
            outreach=link,
            corporation=corporation,
            activity="mining",
            when="evenings",
            region="EU",
            experience="experienced",
            size="big",
            visitor="a",
        )
        for name, status in (("x", "accepted"), ("y", "pending")):
            EveCorporationApplication.objects.create(
                user=User.objects.create(username=name),
                corporation_id=corporation.pk,
                status=status,
                outreach=link,
            )
        (row,) = self.client.get(URL, **self.auth).json()
        self.assertEqual(
            (2, 1, 2, 1),
            tuple(
                row[key]
                for key in ("opened", "finished", "applied", "accepted")
            ),
        )
        self.assertEqual(
            [
                {
                    "corporation_id": 98000001,
                    "corporation_name": "Miner",
                    "pilots": 1,
                }
            ],
            row["matched"],
        )

    def test_the_best_links_come_first(self):
        self.grant()
        corporation = EveCorporation.objects.create(
            corporation_id=98000001, name="Miner"
        )

        def link(name, opened=0, applied=0, accepted=0):
            made = ScoutOutreach.objects.create(
                code=name[:12], surface="other", name=name
            )
            for index in range(opened):
                ScoutOutreachClick.objects.create(
                    outreach=made, target="quiz", visitor=str(index)
                )
            for index in range(applied):
                EveCorporationApplication.objects.create(
                    user=User.objects.create(username=f"{name}{index}"),
                    corporation_id=corporation.pk,
                    status="accepted" if index < accepted else "pending",
                    outreach=made,
                )

        link("opened", opened=3)
        link("applied", applied=2)
        link("accepted", applied=1, accepted=1)
        link("quiet")
        link("new")
        self.assertEqual(
            ["accepted", "applied", "opened", "new", "quiet"], self.names()
        )

    def test_the_list_costs_the_same_for_many_links(self):
        self.grant()

        ScoutOutreach.objects.create(
            code="a", surface="eve", name="a", created_by=self.user
        )
        # Permissions are read once and kept, so the first answer doesn't count.
        self.names()
        with CaptureQueriesContext(connection) as one:
            self.names()
        for code in "bcdefg":
            ScoutOutreach.objects.create(
                code=code, surface="eve", name=code, created_by=self.user
            )
        with self.assertNumQueries(len(one)):
            self.names()
