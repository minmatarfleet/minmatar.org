"""Seed the end-to-end stack's database and print the personas' tokens.

    python manage.py seed_e2e --settings=app.settings_e2e

Builds on tech/testdata.py (the alliance, a member corporation, a doctrine
fitting, a live and a finished fleet; the live one runs the AC Rifter), adds a Fortizar (structure) fit, two pending fitting changes, a live disclosed campaign
(``e2e-push``) and the personas the e2e harness (frontend/app/testing/e2e/)
signs in as:

- admin: superuser, CEO of the member corporation, FC of the fleets.
- member: an alliance pilot with a main character and no extra rights.
- outsider: signed in, with no character.
- fc: an alliance pilot in Pulse / Fleet Commanders, no superuser.

- applicant: Teo Harrowind, an invented pilot whose application to
  Capitals / Dreads waits for the chief's membership review; the group's
  other applicants, members and a former member are in _membership_review.py.

Prints {"personas": {name: {"user_id", "token"}}} as JSON on the last line.
Run it on an empty, migrated database; it refuses one that has users.
"""

import json
import sys
from contextlib import contextmanager, redirect_stdout
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from campaigns.models import (
    Campaign,
    CampaignCoordinator,
    CampaignParty,
    CampaignStatus,
    PartySide,
)

from discord.forwarding.matching import Event, Owner
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordRole,
    DiscordUser,
)
from eveonline.helpers.characters import (
    set_primary_character,
    user_primary_character,
)
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID as ALLIANCE_ID
from eveonline.models import EveAlliance, EveCharacter, EveCorporation
from fittings.helpers.fitting_changes import (
    build_fitting_payload_from_instance,
)
from fittings.models import (
    PROTECTION_TIER_NON_STRATEGIC,
    ChangeRequestSource,
    EveFitting,
    EveFittingChangeRequest,
)
from fleets.models import EveFleet, EveFleetFitting
from intel.models import (
    CapitalPilot,
    CapitalSighting,
    CapitalTarget,
    IntelEntity,
)
from groups.models import AffiliationType
from groups.tasks import update_affiliation
from groups.helpers.feature_access import clear_feature_cache
from groups.management.commands.sync_pilot_features import (
    Command as SyncPilotFeatures,
)
from tech import testdata

from ._membership_review import seed_membership_review
from users.jwt_auth import encode_jwt

MEMBER_ID = 2
CAPITAL_ALLIANCE_ID = 99000901
FC_ID = 5
FC_CHARACTER_ID = 123460
OUTSIDER_ID = 3
# A tribe group with one skill requirement, for the Chiefs tab specs.
TRIBE_ID = 901
TRIBE_GROUP_ID = 902
# Pulse / Fleet Commanders, whose Members tab shows the commanders (#3702).
PULSE_TRIBE_ID = 960
FLEET_COMMANDERS_GROUP_ID = 961
COORDINATOR_ID = 4
# The planner specs' order and its one item (#3531).
ORDER_ID = 3531
MEMBER_CHARACTER_ID = 123458
# A corporation with the bot on its server, for Settings > Fleet pings.
CHANNEL_CORPORATION_ID = 98000950
CHANNEL_GUILD_ID = 900000000000000950
CHANNEL_ID = 900000000000000951
# A pilot from another alliance, invited to help run the campaign.
COORDINATOR_CHARACTER_ID = 123459


SIGNALS = (
    signals.pre_save,
    signals.post_save,
    signals.pre_delete,
    signals.post_delete,
    signals.m2m_changed,
)


@contextmanager
def signals_restored():
    """Put every model signal receiver back afterwards.

    Seeding disconnects the receivers that call Discord and ESI (here and in
    tech/testdata.py). In the e2e stack that is a separate process; in the
    test suite the rest of the run needs them back.
    """
    saved = {signal: list(signal.receivers) for signal in SIGNALS}
    try:
        yield
    finally:
        for signal, receivers in saved.items():
            with signal.lock:
                signal.receivers = receivers
                signal.sender_receivers_cache.clear()


def mute_discord_signals():
    """The stack never talks to Discord: drop the role-sync receivers."""
    signals.post_save.disconnect(sender=Group, dispatch_uid="group_post_save")
    signals.pre_save.disconnect(
        sender=DiscordRole,
        dispatch_uid="resolve_existing_discord_role_from_server",
    )
    signals.m2m_changed.disconnect(
        sender=User.groups.through, dispatch_uid="user_group_changed"
    )


def seed_affiliations(alliance: EveAlliance):
    """Guest (the default) and Alliance (the member alliance), as the
    reference fixtures (fixtures/data/03_affiliation_types.json) define them.

    The fixtures themselves don't load on an empty SQLite database: they
    point at alliance and corporation rows that only the dev database has.
    """
    guest = AffiliationType.objects.create(
        name="Guest",
        group=Group.objects.create(name="Guest"),
        priority=0,
        default=True,
    )
    member = AffiliationType.objects.create(
        name="Alliance",
        group=Group.objects.create(name="Alliance"),
        priority=15,
        requires_trial=False,
    )
    member.alliances.add(alliance)
    return guest, member


def seed_campaign() -> Campaign:
    """A live, disclosed strategic campaign with an enemy and Battles on."""
    now = timezone.now()
    campaign = Campaign.objects.create(
        slug="e2e-push",
        short_code="E2E",
        name="E2E Push",
        tagline="Hold the line",
        description_md="Take the fight to them.",
        kind="strategic",
        status=CampaignStatus.ACTIVE,
        start_at=now - timedelta(days=7),
        end_at=now + timedelta(days=21),
        destruction_enabled=True,
    )
    CampaignParty.objects.create(
        campaign=campaign,
        side=PartySide.ENEMY,
        alliance_id=1988009451,
        name="Curatores Veritatis Alliance",
        ticker="CVA",
    )
    return campaign


def _token(user: User) -> str:
    """The claims a Discord login signs (users.jwt_auth)."""
    return encode_jwt(
        {
            "user_id": user.id,
            "username": user.username,
            "avatar": "",
            "is_superuser": user.is_superuser,
            "sub": user.username,
        }
    )


class Command(BaseCommand):
    help = "Seed the e2e database and print the personas' tokens as JSON."

    def handle(self, *args, **options):
        if User.objects.exists():
            raise CommandError(
                "seed_e2e needs an empty database; it found users."
            )
        # The helpers print as they go; stdout carries only the JSON.
        with signals_restored(), redirect_stdout(sys.stderr):
            personas = self.seed()
        self.stdout.write(json.dumps({"personas": personas}))

    def seed(self) -> dict:
        mute_discord_signals()
        testdata.disable_signals()
        admin = testdata.setup_users()  # users 1 (admin) and 2
        main = testdata.setup_orgs(admin)
        testdata.setup_fittings()
        testdata.setup_fleets(main)
        seed_fleet_ships(EveFleet.objects.get(id=123))
        seed_structure_fit()
        seed_change_requests(User.objects.get(id=MEMBER_ID))
        campaign = seed_campaign()
        # The Battles tab's cases: mixed sides, a pre-start report, unknown sides, a third party next to ours.
        call_command(
            "seed_campaign_battles",
            "--slug",
            campaign.slug,
            "--allow-non-debug",
            stdout=sys.stderr,
        )

        member = User.objects.get(id=MEMBER_ID)
        member.username = "MemberPilot"
        member.save()
        corp = EveCorporation.objects.get(corporation_id=23456)
        character = EveCharacter.objects.create(
            character_id=MEMBER_CHARACTER_ID, character_name="Member Pilot"
        )
        testdata.setup_char(character, corp, member)
        character.save()
        set_primary_character(member, character)

        outsider = User.objects.create(id=OUTSIDER_ID, username="Outsider")

        coordinator = User.objects.create(
            id=COORDINATOR_ID, username="FrontCoordinator"
        )
        EveCharacter.objects.create(
            character_id=COORDINATOR_CHARACTER_ID,
            character_name="Front Coordinator",
            user=coordinator,
        )
        CampaignCoordinator.objects.create(
            campaign=campaign,
            character_id=COORDINATOR_CHARACTER_ID,
            character_name="Front Coordinator",
        )

        fc = seed_fleet_commander(corp)

        for user in (admin, member, outsider, coordinator, fc):
            DiscordUser.objects.create(
                id=900000000000000000 + user.id,
                user=user,
                discord_tag=f"{user.username}#0",
            )

        seed_tribe_group()
        seed_industry_product()
        seed_freight_route()
        seed_industry_structure()
        seed_industry_order(user_primary_character(admin))
        seed_capital_intel()
        seed_media()
        seed_channel_posts()

        seed_affiliations(EveAlliance.objects.get(alliance_id=ALLIANCE_ID))
        for user in (admin, member, outsider, coordinator, fc):
            update_affiliation(user.id)
        join_fleet_commanders(fc, admin)
        review_personas = seed_membership_review(admin)

        clear_feature_cache()
        SyncPilotFeatures(stdout=sys.stderr, stderr=sys.stderr).handle()
        clear_feature_cache()

        return {
            name: {"user_id": user.id, "token": _token(user)}
            for name, user in (
                ("admin", admin),
                ("member", member),
                ("outsider", outsider),
                ("coordinator", coordinator),
                ("fc", fc),
                ("applicant", review_personas["applicant"]),
            )
        }


def seed_fleet_commander(corp: EveCorporation) -> User:
    """An FC who is no superuser, so FC-only pages are shown to open for
    the tribe group and not just for admins."""
    user = User.objects.create(id=FC_ID, username="FleetCommander")
    character = EveCharacter.objects.create(
        character_id=FC_CHARACTER_ID, character_name="Fleet Commander"
    )
    testdata.setup_char(character, corp, user)
    character.save()
    set_primary_character(user, character)
    return user


def join_fleet_commanders(user: User, strategic: User):
    """After the affiliation pass, which removes tribe memberships from a
    user who has no affiliation yet. `strategic` (the admin, FC of the seeded
    fleets) holds the Strategic FC rank, so the Members tab shows two tiers."""
    # pylint: disable=import-outside-toplevel
    from tribes.models import (
        Tribe,
        TribeGroup,
        TribeGroupMembership,
        TribeGroupRank,
    )

    tribe, _ = Tribe.objects.get_or_create(
        slug="pulse", defaults={"id": PULSE_TRIBE_ID, "name": "Pulse"}
    )
    group, _ = TribeGroup.objects.get_or_create(
        code="pulse.fleet-commanders",
        defaults={
            "id": FLEET_COMMANDERS_GROUP_ID,
            "tribe": tribe,
            "name": "Fleet Commanders",
        },
    )
    rank = TribeGroupRank.objects.create(
        tribe_group=group, name="Strategic FC", code="strategic", sort_order=1
    )
    TribeGroupMembership.objects.create(
        user=user,
        tribe_group=group,
        status=TribeGroupMembership.STATUS_ACTIVE,
    )
    TribeGroupMembership.objects.create(
        user=strategic,
        tribe_group=group,
        status=TribeGroupMembership.STATUS_ACTIVE,
        rank=rank,
    )


def seed_capital_intel():
    """One tracked alliance with an active, an inactive, a not yet checked
    and a moved-on capital pilot, for the capital intel spec."""
    now = timezone.now()
    this_month = now.date().replace(day=1)
    CapitalTarget.objects.create(
        alliance_id=CAPITAL_ALLIANCE_ID,
        name="E2E Hostiles",
        history_complete=True,
        synced_on=now.date(),
    )
    entity_names = {}
    for entity_id, kind, name in (
        (CAPITAL_ALLIANCE_ID, "alliance", "E2E Hostiles"),
        (99000902, "alliance", "E2E Elsewhere"),
        (98000901, "corporation", "Hostile Heavy Industries"),
        (98000902, "corporation", "Somewhere Else Inc"),
    ):
        IntelEntity.objects.create(eve_id=entity_id, kind=kind, name=name)
        entity_names[entity_id] = name
    # character id, name, current alliance, corporation, months since
    # active (None: not checked yet), hulls, time zone.
    for character_id, name, alliance_id, corp_id, idle, hulls, zone in (
        (
            95000001,
            "Dread Active",
            CAPITAL_ALLIANCE_ID,
            98000901,
            0,
            [485, 547],
            "EU",
        ),
        (
            95000002,
            "Titan Sleeper",
            CAPITAL_ALLIANCE_ID,
            98000901,
            14,
            [30],
            "US",
        ),
        (
            95000003,
            "Fax Unchecked",
            CAPITAL_ALLIANCE_ID,
            98000901,
            None,
            [1538],
            "",
        ),
        (95000004, "Carrier Gone", 99000902, 98000902, 1, [547], "AU"),
    ):
        seen = now - timedelta(days=30 * (idle or 0) + 3)
        pilot = CapitalPilot.objects.create(
            character_id=character_id,
            name=name,
            alliance_id=alliance_id,
            corporation_id=corp_id,
            corporation_name=entity_names[corp_id],
            alliance_name=entity_names[alliance_id],
            activity_month=(
                None
                if idle is None
                else (this_month - timedelta(days=30 * idle)).replace(day=1)
            ),
            activity_checked_at=None if idle is None else now,
            history_read_at=now,
            hull_groups=hulls,
            last_capital_at=seen,
            time_zone=zone,
        )
        CapitalSighting.objects.create(
            pilot=pilot,
            killmail_id=character_id,
            ship_type_id=19720,
            group_id=hulls[0],
            killed_at=seen,
            alliance_id=CAPITAL_ALLIANCE_ID,
        )


def seed_media():
    """Stories on /media/approvals/: one waiting for approval (a TikTok clip,
    an Instagram Reel and a Discord #news post, proposed for two days from now), and two
    approved clips in the TikTok drafts waiting for their post's link.
    Agent drafts (no submitter), so marking one posted sends no Discord DM
    in the stack."""
    # pylint: disable=import-outside-toplevel
    from publishing.models import (
        Story,
        StoryStatus,
        Submission,
        SubmissionKind,
        SubmissionSource,
        SubmissionStatus,
        TikTokPost,
        TikTokStatus,
    )

    proposed = (timezone.now() + timedelta(days=2)).replace(
        hour=18, minute=0, second=0, microsecond=0
    )
    story = Story.objects.create(
        title="Rifter knife fight in Amamake",
        origin_note="From the AAR",
        source=SubmissionSource.AGENT,
        proposed_for=proposed,
        discord_text="New clip: a Rifter knife fight in Amamake.",
    )
    Submission.objects.create(
        story=story,
        kind=SubmissionKind.CLIP,
        source=SubmissionSource.AGENT,
        caption="Rifter knife fight in Amamake",
        credit_name="Member Pilot",
        music="eve",
        fit_line="Fits: TikTok clip, 1080p60, 0:42.",
        status=SubmissionStatus.WAITING,
    )
    Submission.objects.create(
        story=story,
        kind=SubmissionKind.REEL,
        source=SubmissionSource.AGENT,
        caption="Rifter knife fight in Amamake",
        credit_name="Member Pilot",
        music="eve",
        fit_line="Fits: Instagram Reel, 1080p60, 0:42.",
        status=SubmissionStatus.WAITING,
    )
    for caption in ("Slasher kites a Punisher", "Wolf solo in Huola"):
        approved = Story.objects.create(
            title=caption,
            source=SubmissionSource.AGENT,
            status=StoryStatus.APPROVED,
            approved_at=timezone.now(),
        )
        drafted = Submission.objects.create(
            story=approved,
            kind=SubmissionKind.CLIP,
            source=SubmissionSource.AGENT,
            caption=caption,
            credit_name="Member Pilot",
            music="none",
            fit_line="Fits: TikTok clip, 1080p30, 0:18.",
            status=SubmissionStatus.DRAFTED,
            files_deleted_at=timezone.now(),
        )
        TikTokPost.objects.create(
            submission=drafted,
            caption=f"{caption}\n\nShot by Member Pilot for Minmatar Fleet"
            "\n\n#EVEOnline #Minmatar",
            status=TikTokStatus.IN_DRAFTS,
            in_drafts_at=timezone.now(),
        )


def seed_freight_route():
    """A standard route Jita → Amamake, so the freight calculator has its two
    preset stations and can price a haul. The systems come from migrations."""
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveLocation
    from freight.models import EveFreightRoute

    ends = [
        EveLocation.objects.create(
            location_id=location_id,
            location_name=name,
            short_name=short_name,
            solar_system_id=system_id,
            solar_system_name=system_name,
            is_structure=True,
            freight_active=True,
        )
        for location_id, name, short_name, system_id, system_name in (
            (
                1035000000001,
                "Jita - E2E Depot",
                "Jita Depot",
                30000142,
                "Jita",
            ),
            (
                1035000000002,
                "Amamake - E2E Freeport",
                "Amamake Freeport",
                30002537,
                "Amamake",
            ),
        )
    ]
    EveFreightRoute.objects.create(
        origin_location=ends[0],
        destination_location=ends[1],
        isk_per_m3=500,
    )


def seed_industry_product():
    """A produced Rifter, so the order form (/industry/orders/create) renders.
    bulk_create skips IndustryProduct.save(), which reads blueprints from the SDE.
    """
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup, EveType

    from industry.models import IndustryProduct
    from industry.models.product import Strategy

    category, _ = EveCategory.objects.get_or_create(
        id=6, defaults={"name": "Ship", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=25,
        defaults={
            "name": "Frigate",
            "published": True,
            "eve_category": category,
        },
    )
    rifter, _ = EveType.objects.get_or_create(
        id=587,
        defaults={"name": "Rifter", "eve_group": group, "published": True},
    )
    IndustryProduct.objects.bulk_create(
        [IndustryProduct(eve_type=rifter, strategy=Strategy.PRODUCED)]
    )


def seed_industry_structure():
    """A refinery nobody has set taxes for, so pilots can suggest them."""
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveLocation

    EveLocation.objects.create(
        location_id=1035000000003,
        location_name="Amamake - E2E Refinery",
        short_name="E2E Refinery",
        solar_system_id=30002537,
        solar_system_name="Amamake",
        is_structure=True,
        type_id=35836,  # Tatara
    )


def seed_industry_order(character):
    """An order for ten Rifters: the planner opens on an order's item without
    the SDE snapshot. After seed_industry_product, which makes the Rifter."""
    # pylint: disable=import-outside-toplevel
    from industry.models import IndustryOrder, IndustryOrderItem

    order = IndustryOrder.objects.create(
        id=ORDER_ID,
        character=character,
        needed_by=timezone.now().date() + timedelta(days=30),
    )
    IndustryOrderItem.objects.create(
        id=ORDER_ID, order=order, eve_type_id=587, quantity=10
    )


def seed_fleet_ships(fleet):
    """The live fleet runs the AC Rifter, so pilots can pick a ship for it."""
    fitting = EveFitting.objects.get(name="AC Rifter")
    EveFleetFitting.objects.get_or_create(
        eve_fleet=fleet,
        fitting=fitting,
        defaults={"name": fitting.name, "ship_id": fitting.ship_id},
    )


def seed_structure_fit():
    """A Fortizar fit, so the fitting pages show a structure's service rack."""
    EveFitting.objects.get_or_create(
        name="[FL33T] Home Fortizar",
        defaults={
            "ship_id": 35833,
            "description": "Staging citadel",
            "eft_format": "\n".join(
                [
                    "[Fortizar, [FL33T] Home Fortizar]",
                    "[Empty Low slot]",
                    "",
                    "[Empty Med slot]",
                    "",
                    "Standup Anticapital Missile Launcher I",
                    "",
                    "Standup L-Set Ammunition Manufacturing Efficiency I",
                    "",
                    "Standup Market Hub I",
                    "Standup Cloning Center I",
                    "[Empty Service slot]",
                    "",
                    "",
                    "Standup Einherji I x6",
                    "Nitrogen Fuel Block x500",
                ]
            ),
        },
    )


def seed_change_requests(submitter):
    """Two fitting edits in the doctrine review stream: the Fortizar's from
    the site, then the Rifter's from an AI assistant (so it opens first)."""
    for name, source in (
        ("[FL33T] Home Fortizar", ChangeRequestSource.SITE),
        ("AC Rifter", ChangeRequestSource.ASSISTANT),
    ):
        fitting = EveFitting.objects.get(name=name)
        payload = build_fitting_payload_from_instance(fitting)
        payload["description"] = f"New guide text for {name}"
        EveFittingChangeRequest.objects.create(
            fitting=fitting,
            tier=PROTECTION_TIER_NON_STRATEGIC,
            change_kind="fitting_versioned",
            payload=payload,
            submitted_by=submitter,
            submit_note="The guide was out of date.",
            submitted_via=source,
        )


def seed_channel_posts():
    """A corporation whose Discord has the bot and a schedule channel picked
    (#3556), for Settings > Fleet pings. Discord is never reached, so the
    picker offers only the channel already picked."""
    corporation = EveCorporation.objects.create(
        corporation_id=CHANNEL_CORPORATION_ID,
        name="E2E Channel Posts",
        discord_guild=DiscordGuild.objects.create(
            guild_id=CHANNEL_GUILD_ID, name="E2E Channel Server"
        ),
        discord_bot_status=EveCorporation.DISCORD_BOT_OK,
    )
    channel = DiscordChannel.objects.create(
        guild=corporation.discord_guild,
        channel_id=CHANNEL_ID,
        name="fleet-times",
        channel_type="text",
    )
    DiscordChannelForwardingRule.objects.create(
        channel=channel,
        event=Event.FLEET_SCHEDULE,
        owner=Owner.CORPORATION,
        corporation=corporation,
    )


def seed_tribe_group():
    """Capitals / Dreadnoughts with one requirement (Capital Ships IV)."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup, EveType

    from tribes.models import (
        Tribe,
        TribeGroup,
        TribeGroupRequirement,
        TribeGroupRequirementSkill,
    )

    category, _ = EveCategory.objects.get_or_create(
        id=16, defaults={"name": "Skill", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=257,
        defaults={
            "name": "Spaceship Command",
            "published": True,
            "eve_category": category,
        },
    )
    skill, _ = EveType.objects.get_or_create(
        id=20533,
        defaults={
            "name": "Capital Ships",
            "eve_group": group,
            "published": True,
        },
    )
    tribe = Tribe.objects.create(id=TRIBE_ID, name="Capitals", slug="capitals")
    tribe_group = TribeGroup.objects.create(
        id=TRIBE_GROUP_ID, tribe=tribe, name="Dreadnoughts"
    )
    requirement = TribeGroupRequirement.objects.create(tribe_group=tribe_group)
    TribeGroupRequirementSkill.objects.create(
        requirement=requirement, eve_type=skill, minimum_level=4
    )
