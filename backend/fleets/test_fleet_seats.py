"""Filling a fleet's ship seats: who is likely to come, the list of owners in
that order, and invites that keep the ship they were for
(docs/fleets/private-fleets.md, "Likely to come")."""

from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from eveonline.models import EveCharacter, EveCharacterAsset, EvePlayer
from fleets.helpers.invite_chance import (
    CHANCES,
    compute_chances,
    fleets_flown,
    in_ten,
    refresh_chances,
    same_time_of_day,
)
from fleets.helpers.private_fleet_discord import invite_embed
from fleets.helpers.private_fleets import send_wave, stop_fleet_invites
from fleets.helpers.ship_targets import line_owners
from fleets.models import (
    EveFleetComing,
    EveFleetInstance,
    EveFleetInstanceMember,
    EveFleetInvite,
    EveFleetShipTarget,
)
from fleets.test_private_fleets import (  # noqa: F401 pylint: disable=unused-import
    setUpModule,
    tearDownModule,
)
from fleets.test_ship_targets import (
    GUARDIAN,
    LIF,
    LOGISTICS,
    REVELATION,
    ShipTargetTestBase,
)
from idle_assets.models import HullUse
from tribes.tests.publishing_fixtures import make_user


class SeatsTestBase(ShipTargetTestBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.start = timezone.now() + timedelta(hours=20)

    def flew(self, *users, ago=timedelta(days=7), **fields):
        """A fleet that is over, with these pilots in it."""
        values = {
            "invite_only": False,
            "status": "complete",
            "start_time": self.start - ago,
        }
        fleet = self.private_fleet(**{**values, **fields})
        instance = EveFleetInstance.objects.create(
            id=fleet.id, eve_fleet=fleet, end_time=timezone.now()
        )
        for user in (self.strat, *users):
            character = EveCharacter.objects.filter(user=user).first()
            EveFleetInstanceMember.objects.create(
                eve_fleet_instance=instance,
                character_id=character.character_id,
                character_name=character.character_name,
                ship_type_id=GUARDIAN,
                ship_name="Guardian",
                solar_system_id=1,
                solar_system_name="Somewhere",
                squad_id=1,
                wing_id=1,
            )
        return fleet

    def standard_fleet(self, **fields):
        return self.private_fleet(
            **{"invite_only": False, "start_time": self.start, **fields}
        )

    def owners(self, fleet, line, user=None):
        return self.call(
            "get",
            f"/{fleet.id}/targets/{line.id}/owners",
            user or self.strat,
        )

    def pilots(self, fleet, line):
        response = self.owners(fleet, line)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["pilots"]

    def send(self, fleet, **payload):
        with patch("discord.outbox.on_commit_enqueue"):
            return self.call(
                "post", f"/{fleet.id}/invites/waves", self.strat, payload
            )


class ChanceTests(SeatsTestBase):
    def test_same_time_of_day_wraps_midnight(self):
        late = timezone.now().replace(hour=23, minute=0, second=0)
        self.assertTrue(same_time_of_day(late, late + timedelta(hours=2)))
        self.assertTrue(same_time_of_day(late + timedelta(days=9), late))
        self.assertFalse(
            same_time_of_day(late, late + timedelta(hours=2, minutes=1))
        )

    def test_counts_fleets_at_the_same_time_in_the_60_days_before(self):
        self.flew(self.pilot, ago=timedelta(days=3))
        self.flew(self.pilot, ago=timedelta(days=3, hours=2))
        self.flew(ago=timedelta(days=4))
        # Another time of day, too long ago, and a private one.
        self.flew(self.pilot, ago=timedelta(days=5, hours=5))
        self.flew(self.pilot, ago=timedelta(days=61))
        self.flew(self.pilot, ago=timedelta(days=6), invite_only=True)
        total, flown = fleets_flown([self.pilot.id], self.start)
        self.assertEqual((total, flown), (3, {self.pilot.id: 2}))

    def test_two_characters_in_one_fleet_count_once(self):
        fleet = self.flew(self.pilot)
        alt = EveCharacter.objects.create(
            character_id=555001, character_name="Alt", user=self.pilot
        )
        member = EveFleetInstanceMember.objects.filter(
            eve_fleet_instance__eve_fleet=fleet
        ).first()
        member.pk, member.character_id = None, alt.character_id
        member.save()
        _, flown = fleets_flown([self.pilot.id], self.start)
        self.assertEqual(flown, {self.pilot.id: 1})

    def invited(self, fleet, user, **fields):
        number = fleet.invite_waves.count() + 1
        return EveFleetInvite.objects.create(
            eve_fleet=fleet,
            wave=fleet.invite_waves.create(number=number),
            user=user,
            dm_delivered=fields.pop("dm_delivered", True),
            **fields,
        )

    @patch("fleets.helpers.invite_chance.MIN_INVITES", 2)
    def test_shares_of_past_invites_that_came(self):
        # The pilot flew one fleet before each of these; one was joined.
        self.flew(self.pilot, ago=timedelta(days=20))
        came = self.flew(self.pilot, ago=timedelta(days=10))
        missed = self.flew(ago=timedelta(days=9))
        for fleet in (came, missed):
            self.invited(fleet, self.pilot)
            self.invited(fleet, self.outsider)
        # Never reached them, so it says nothing.
        self.invited(missed, self.no_discord, dm_delivered=False)
        # Nobody was seen in it, so nobody can have come.
        untracked = self.standard_fleet(
            status="complete", start_time=self.start - timedelta(days=8)
        )
        self.invited(untracked, self.pilot)
        chances = compute_chances()
        self.assertEqual(chances[1], 0.5)
        self.assertEqual(chances[0], 0.0)
        # Too few invites in the groups above: the nearest one below.
        self.assertEqual(chances[15], 0.5)

    def test_no_chances_from_too_few_invites(self):
        self.invited(self.flew(self.pilot), self.pilot)
        self.assertEqual(compute_chances(), {})
        self.assertEqual(refresh_chances(), 0)
        self.assertEqual(CHANCES.get(), {})

    def test_never_shown_as_none_or_all(self):
        self.assertEqual([in_ten(0.0), in_ten(0.47), in_ten(1.0)], [1, 5, 9])


class OwnersOrderTests(SeatsTestBase):
    def setUp(self):
        super().setUp()
        self.fleet = self.standard_fleet()
        self.logi = self.line(self.fleet, "Logistics", 6, groups=[LOGISTICS])

    def names(self):
        return [row["user_id"] for row in self.pilots(self.fleet, self.logi)]

    def test_chance_then_form_up_then_last_flown(self):
        CHANCES.store({15: 0.9, 10: 0.7, 6: 0.5, 3: 0.4, 1: 0.6, 0: 0.1})
        third = make_user("third", perms=("view_evefleet",))
        EveCharacter.objects.filter(user=third).update(
            alliance_id=EveCharacter.objects.get(user=self.pilot).alliance_id
        )
        formup = self.fleet.location.solar_system_name
        self.own(self.pilot, GUARDIAN, location="Jita IV - Moon 4")
        self.own(self.outsider, GUARDIAN, location=f"{formup} - Home")
        self.own(third, GUARDIAN, location="Jita IV - Moon 4")
        HullUse.objects.create(
            user=third, type_id=GUARDIAN, last_used=timezone.now()
        )
        self.assertEqual(
            self.names(), [self.outsider.id, third.id, self.pilot.id]
        )
        # Flying a fleet at this time puts the last one first.
        self.flew(self.pilot)
        rows = self.pilots(self.fleet, self.logi)
        self.assertEqual(rows[0]["user_id"], self.pilot.id)
        self.assertEqual(rows[0]["in_ten"], 6)
        self.assertEqual(rows[0]["fleets_flown"], 1)
        self.assertEqual(rows[1]["in_ten"], 1)

    def test_more_pilots_take_no_more_queries(self):
        CHANCES.store({15: 0.9, 0: 0.1})
        self.own(self.pilot, GUARDIAN)
        self.flew(self.pilot)
        with CaptureQueriesContext(connection) as one:
            line_owners(self.fleet, self.logi)
        for index in range(3):
            extra = make_user(f"extra{index}", perms=("view_evefleet",))
            EveCharacter.objects.filter(user=extra).update(
                alliance_id=EveCharacter.objects.get(
                    user=self.pilot
                ).alliance_id
            )
            self.own(extra, GUARDIAN)
            self.flew(extra)
        with self.assertNumQueries(len(one)):
            rows = line_owners(self.fleet, self.logi)["pilots"]
        self.assertEqual(len(rows), 4)

    def test_explains_the_groups(self):
        CHANCES.store({15: 0.9, 10: 0.7, 6: 0.5, 3: 0.4, 1: 0.2, 0: 0.1})
        body = self.owners(self.fleet, self.logi).json()
        self.assertEqual(
            [
                (row["fleets_from"], row["fleets_to"], row["in_ten"])
                for row in body["chances"]
            ],
            [
                (15, None, 9),
                (10, 14, 7),
                (6, 9, 5),
                (3, 5, 4),
                (1, 2, 2),
                (0, 0, 1),
            ],
        )

    def test_without_chances_the_most_fleets_come_first(self):
        self.own(self.outsider, GUARDIAN)
        self.own(self.pilot, GUARDIAN, location="Jita IV - Moon 4")
        self.flew(self.pilot)
        rows = self.pilots(self.fleet, self.logi)
        self.assertEqual(rows[0]["user_id"], self.pilot.id)
        self.assertIsNone(rows[0]["in_ten"])

    def test_leaves_out_who_cant_fly_it_or_has_it_in_asset_safety(self):
        self.own(self.pilot, GUARDIAN)
        self.own(self.outsider, GUARDIAN)
        use = HullUse.objects.create(
            user=self.pilot, type_id=GUARDIAN, can_fly=False
        )
        self.assertEqual(self.names(), [self.outsider.id])
        # Skills we haven't read don't count against them.
        HullUse.objects.filter(pk=use.pk).update(can_fly=None)
        self.assertEqual(len(self.names()), 2)
        EveCharacterAsset.objects.filter(character__user=self.pilot).update(
            in_asset_safety=True
        )
        self.assertEqual(self.names(), [self.outsider.id])

    def test_shows_the_main_of_whoever_owns_it(self):
        alt = EveCharacter.objects.create(
            character_id=555002,
            character_name="Alt",
            user=self.pilot,
            alliance_id=EveCharacter.objects.get(user=self.pilot).alliance_id,
        )
        main = EveCharacter.objects.exclude(pk=alt.pk).get(user=self.pilot)
        EvePlayer.objects.update_or_create(
            user=self.pilot, defaults={"primary_character": main}
        )
        EveCharacterAsset.objects.create(
            character=alt,
            type_id=GUARDIAN,
            type_name="Guardian",
            location_id=1,
            location_name="Jita IV - Moon 4",
        )
        (row,) = self.pilots(self.fleet, self.logi)
        self.assertEqual(row["character_name"], main.character_name)

    def test_who_cant_be_invited_comes_last_with_why(self):
        self.own(self.pilot, GUARDIAN)
        self.own(self.outsider, GUARDIAN, location="Jita IV - Moon 4")
        other = self.standard_fleet()
        send_wave(other, sent_by=self.strat, user_ids=[self.pilot.id])
        rows = self.pilots(self.fleet, self.logi)
        self.assertEqual(
            [(row["user_id"], row["blocked"]) for row in rows],
            [(self.outsider.id, None), (self.pilot.id, "capped")],
        )
        self.assertIsNotNone(rows[1]["free_at"])
        stop_fleet_invites(self.outsider)
        EveFleetComing.objects.create(eve_fleet=self.fleet, user=self.pilot)
        self.assertEqual(
            {
                row["user_id"]: row["blocked"]
                for row in self.pilots(self.fleet, self.logi)
            },
            {self.outsider.id: "opted_out", self.pilot.id: "signed_up"},
        )

    def test_only_strategic_fcs_get_the_list(self):
        fc = make_user("smallgang", perms=("view_evefleet", "add_evefleet"))
        fleet = self.standard_fleet(type="non_strategic", created_by=fc)
        line = self.line(fleet, "Logistics", 2, types=[GUARDIAN])
        self.assertEqual(self.owners(fleet, line, fc).status_code, 404)
        self.assertEqual(self.owners(fleet, line, self.pilot).status_code, 404)
        # The FC still has the rest of the tab.
        invites = self.call("get", f"/{fleet.id}/invites", fc)
        self.assertEqual(invites.status_code, 200, invites.content)
        self.assertIs(invites.json()["can_see_owners"], False)
        mine = self.call("get", f"/{self.fleet.id}/invites", self.strat)
        self.assertIs(mine.json()["can_see_owners"], True)


class SeatInviteTests(SeatsTestBase):
    def setUp(self):
        super().setUp()
        self.fleet = self.standard_fleet()
        self.logi = self.line(self.fleet, "Logistics", 6, groups=[LOGISTICS])
        self.fax = self.line(self.fleet, "FAX", 2, types=[LIF], order=1)

    def seats(self, *picks):
        return [
            {"user_id": user.id, "ship_type_id": hull} for user, hull in picks
        ]

    def test_one_send_for_several_ships_keeps_each_ship(self):
        response = self.send(
            self.fleet,
            seats=self.seats((self.pilot, GUARDIAN), (self.outsider, LIF)),
            note="Bring a spare",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.fleet.invite_waves.count(), 1)
        rows = {
            row["user_id"]: row
            for row in self.call(
                "get", f"/{self.fleet.id}/invites", self.strat
            ).json()["invites"]
        }
        self.assertEqual(
            [
                (rows[u.id]["source_kind"], rows[u.id]["source_name"])
                for u in (self.pilot, self.outsider)
            ],
            [("seat", "Logistics"), ("seat", "FAX")],
        )
        self.assertEqual(rows[self.pilot.id]["seat_id"], self.logi.id)

    def test_the_seat_follows_a_renamed_line(self):
        self.send(self.fleet, seats=self.seats((self.pilot, GUARDIAN)))
        EveFleetShipTarget.objects.filter(pk=self.logi.pk).delete()

        def seat():
            (row,) = self.call(
                "get", f"/{self.fleet.id}/invites", self.strat
            ).json()["invites"]
            return row["seat_id"], row["source_name"]

        # The line is gone: what it was called then.
        self.assertEqual(seat(), (None, "Logistics"))
        line = self.line(self.fleet, "Logi", 4, types=[GUARDIAN])
        self.assertEqual(seat(), (line.id, "Logi"))

    def test_refuses_a_ship_the_fleet_no_longer_needs(self):
        response = self.send(
            self.fleet, seats=self.seats((self.pilot, REVELATION))
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(self.fleet.invites.exists())

    def test_the_weekly_cap_still_holds(self):
        send_wave(
            self.standard_fleet(), sent_by=self.strat, user_ids=[self.pilot.id]
        )
        response = self.send(
            self.fleet,
            seats=self.seats((self.pilot, GUARDIAN), (self.outsider, LIF)),
        )
        self.assertEqual(response.json()["invited"], 1)
        self.assertFalse(self.fleet.invites.filter(user=self.pilot).exists())

    def test_the_message_names_the_ship_and_never_the_chance(self):
        CHANCES.store({15: 0.9, 10: 0.7, 6: 0.5, 3: 0.4, 1: 0.2, 0: 0.1})
        self.send(self.fleet, seats=self.seats((self.pilot, GUARDIAN)))
        self.send(self.fleet, user_ids=[self.outsider.id])
        named, plain = self.fleet.invites.order_by("id")
        text = invite_embed(named)["description"]
        self.assertIn("on this fleet in your **Guardian**.", text)
        self.assertNotIn("in 10", str(invite_embed(named)))
        self.assertIn(
            "would like you on this fleet.", invite_embed(plain)["description"]
        )

    def test_a_private_fleets_message_names_the_ship_too(self):
        fleet = self.private_fleet()
        self.line(fleet, "Logistics", 6, groups=[LOGISTICS])
        send_wave(fleet, sent_by=self.strat, seats={self.pilot.id: GUARDIAN})
        text = invite_embed(fleet.invites.get())["description"]
        self.assertIn("in your **Guardian**.", text)

    def test_what_a_pilot_brings_carries_its_hull(self):
        self.send(self.fleet, seats=self.seats((self.pilot, GUARDIAN)))
        self.volunteer(self.fleet, self.pilot, ship_type_id=GUARDIAN)
        (row,) = self.call(
            "get", f"/{self.fleet.id}/invites", self.strat
        ).json()["invites"]
        self.assertEqual(row["ship_type_ids"], [GUARDIAN])

    def test_the_tab_carries_what_the_message_says(self):
        self.send(self.fleet, user_ids=[self.pilot.id])
        body = self.call("get", f"/{self.fleet.id}/invites", self.strat).json()
        embed = invite_embed(self.fleet.invites.get())
        self.assertEqual(embed["title"], f"You're invited: {body['title']}")
        self.assertIn(f"**{body['fc_name']}**", embed["description"])
        formup = next(f for f in embed["fields"] if f["name"] == "Form-up")
        self.assertEqual(formup["value"], body["formup"] or "Ask FC")
