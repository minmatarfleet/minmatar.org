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
- joiner: a pilot with a main and no corporation of ours, who can apply to
  one (_corporation_applying.py).
- hoarder: a superuser with ships and items nobody uses (_idle_assets.py).
- leader: a director of the member corporation and a chief of one tribe
  group, with no other right (_admin_leader.py).
- recruiter: accepts applications and leads no corporation (_recruits.py).
- two_corps: a director of two corporations, with no other right
  (_recruits.py).
- alt_ceo: accepts applications, and an alt is the CEO of an associate
  corporation (_recruits.py).

Prints {"personas": {name: {"user_id", "token"}}} as JSON on the last line.
Run it on an empty, migrated database; it refuses one that has users.
"""

import json
import sys
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth.models import Group, User
from django.db.models import signals
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from campaigns.models import (
    Campaign,
    CampaignCoordinator,
    CampaignDiscordLink,
    CampaignParty,
    CampaignStatus,
    PartySide,
)

from discord.bot_permissions import (
    CREATE_INSTANT_INVITE,
    KICK_MEMBERS,
    MANAGE_ROLES,
)
from discord.forwarding.matching import Event, Owner
from discord.models import (
    DiscordChannel,
    DiscordChannelForwardingRule,
    DiscordGuild,
    DiscordGuildCorporation,
    DiscordRole,
    DiscordUser,
)
from discord.permissions import ADMINISTRATOR, VIEW_CHANNEL
from eveonline.helpers.characters import (
    set_primary_character,
    user_primary_character,
)
from eveonline.constants import MINMATAR_FLEET_ALLIANCE_ID as ALLIANCE_ID
from eveonline.models import (
    EveAlliance,
    EveCharacter,
    EveCharacterTag,
    EveCorporation,
    EveTag,
)
from fittings.helpers.fitting_changes import (
    build_fitting_payload_from_instance,
)
from fittings.models import (
    PROTECTION_TIER_NON_STRATEGIC,
    ChangeRequestSource,
    EveDoctrine,
    EveDoctrineFitting,
    EveFitting,
    EveFittingChangeRequest,
    EveFittingModuleSubstitution,
)
from fittings.variant_fixtures import make_typhoons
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

from ._achievements import seed_achievements
from ._associates import seed_associates
from ._build_planner import seed_build_planner, seed_own, seed_refiners
from ._ship_hauling import seed_ship_hauling
from ._ship_orders import seed_ship_orders
from ._sourcing import seed_sourcing
from ._battle_reports import seed_battle_reports
from ._buyback import seed_buyback
from ._admin_leader import (
    seed_admin_leader,
    seed_ask_claude,
    seed_assistant_requests,
)
from ._corporation_applying import seed_corporation_applying
from ._idle_assets import seed_idle_assets
from ._industry_order import (
    seed_order_with_fittings,
    seed_order_with_navy_ship,
)
from ._lp_purchases import seed_lp_purchases
from ._mining import seed_mining
from ._affiliations import seed_standings
from ._jump_planner import seed_jump_planner
from ._market_report import seed_market_report
from ._mentors import seed_mentors
from ._membership_review import seed_membership_review
from ._fleet_aar import seed_fleet_aars
from ._fleet_media import seed_fleet_media
from ._fleet_schedule import seed_fleet_schedule
from ._dual_citizens import seed_dual_citizens
from ._fleet_seats import seed_fleet_seats
from ._quiz_links import seed_quiz_links
from ._recruits import seed_recruits
from ._site_posts import seed_site_posts
from ._scouting import seed_scouting
from ._srp_losses import seed_srp_losses
from ._tribe_invites import seed_tribe_invites
from structures.models import EveStructureTimer
from users.jwt_auth import encode_jwt

from ._supply_chain import seed_supply_chain

# EveTag description -> title, as in production.
CHARACTER_ROLES = (
    ("dps", "Damage"),
    ("logistics", "Logistics"),
    ("dread", "Dreadnought"),
    ("fax", "FAX"),
    ("carrier", "Carrier"),
    ("hauler", "Hauler"),
    ("industry", "Industry"),
    ("support", "Support"),
)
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
# Whose main can't fit the Brutix Navy Issue and whose alt can (#3802).
FITTER_ID = 3802
FITTER_CHARACTER_ID = 380200
# The planner specs' order and its one item (#3531).
ORDER_ID = 3531
MEMBER_CHARACTER_ID = 123458
# A corporation with the bot on its server, for Settings > Fleet pings.
CHANNEL_CORPORATION_ID = 98000950
CHANNEL_GUILD_ID = 900000000000000950
ALLY_GUILD_ID = 900000000000000960
CHANNEL_ID = 900000000000000951
# A server whose setup another corporation was added to (#4236).
SHARED_CORPORATION_ID = 98000970
SHARED_GUILD_ID = 900000000000000970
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


def seed_timers(campaign: Campaign):
    """The timer board's cases: one out now (of a type that stays up for an
    hour, so the tests have time), one of ours, a named structure in
    the campaign, one days away and one past."""
    now = timezone.now()
    cva = "Curatores Veritatis Alliance"
    ours = EveAlliance.objects.get(alliance_id=ALLIANCE_ID).name
    skyhook = "orbital_skyhook"
    for name, kind, state, system, owner, at, for_campaign in (
        (
            "Customs Office",
            "player_owned_customs_office",
            "armor",
            "Dital",
            cva,
            now - timedelta(minutes=10),
            True,
        ),
        (
            "Orbital Skyhook (Sosala V)",
            skyhook,
            "armor",
            "Sosala",
            ours,
            now + timedelta(hours=3),
            False,
        ),
        (
            "Kourmonen - Gate Keep",
            "fortizar",
            "hull",
            "Kourmonen",
            cva,
            now + timedelta(hours=30),
            True,
        ),
        (
            "Orbital Skyhook (Huola III)",
            skyhook,
            "armor",
            "Huola",
            cva,
            now + timedelta(days=4),
            False,
        ),
        (
            "Orbital Skyhook (Kamela II)",
            skyhook,
            "armor",
            "Kamela",
            cva,
            now - timedelta(days=2),
            True,
        ),
    ):
        EveStructureTimer.objects.create(
            name=name,
            type=kind,
            state=state,
            system_name=system,
            alliance_name=owner,
            timer=at,
            campaign=campaign if for_campaign else None,
        )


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
        seed_timers(campaign)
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
        # A headline from before it had a limit: its slide shows what fits.
        corp.tagline = "Small gang PvP"
        corp.introduction = (
            "MegaCorp is a place to develop your skills, build your wealth, "
            "and grow alongside people who want to see you succeed. "
            "We believe in learning through experience, sharing knowledge "
            "freely, and helping every member become more self-sufficient."
        )
        # The only corporation with a Discord: its title has the logo.
        corp.discord_invite_url = "https://discord.gg/megacorp"
        corp.save(
            update_fields=["tagline", "introduction", "discord_invite_url"]
        )
        character = EveCharacter.objects.create(
            character_id=MEMBER_CHARACTER_ID, character_name="Member Pilot"
        )
        testdata.setup_char(character, corp, member)
        character.save()
        set_primary_character(member, character)

        seed_character_roles(admin)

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
        seed_ally_server(campaign, coordinator)

        fc = seed_fleet_commander(corp)

        for user in (admin, member, outsider, coordinator, fc):
            DiscordUser.objects.create(
                id=900000000000000000 + user.id,
                user=user,
                discord_tag=f"{user.username}#0",
            )

        seed_tribe_group()
        seed_industry_product()
        seed_freight(user_primary_character(admin).character_id)
        seed_lp_store()
        seed_market_restock(fc)
        seed_navy_and_open()
        seed_market_report()
        seed_industry_structure()
        seed_build_planner()
        seed_refiners(member, fc)
        seed_own(fc)
        seed_industry_order(user_primary_character(admin))
        seed_supply_chain(user_primary_character(member))
        seed_capital_intel()
        seed_media()
        seed_channel_posts()
        seed_shared_server()
        seed_site_posts(admin)

        seed_affiliations(EveAlliance.objects.get(alliance_id=ALLIANCE_ID))
        for user in (admin, member, outsider, coordinator, fc):
            update_affiliation(user.id)
        join_fleet_commanders(fc, admin)
        seed_mining(admin, [admin, member, fc])
        review_personas = seed_membership_review(admin)
        fitter = seed_opened_fit(corp)
        seed_ship_hauling(member, fc)
        seed_srp_losses(admin, member, others=[fc, coordinator])
        seed_fleet_aars([admin, member, fc])
        seed_fleet_media([admin, member, fc])
        scout = seed_scouting(fc, corp)
        seed_fleet_schedule(admin, TRIBE_GROUP_ID, FLEET_COMMANDERS_GROUP_ID)
        seed_associates(admin, [member, coordinator])
        seed_lp_purchases(admin, member, fc)
        joiner = seed_corporation_applying(
            EveAlliance.objects.get(alliance_id=ALLIANCE_ID)
        )
        seed_fleet_seats(admin)
        seed_battle_reports(admin, member)
        seed_quiz_links()
        leader = seed_admin_leader(corp, TRIBE_ID)
        recruiter, two_corps, alt_ceo = seed_recruits(corp, leader)
        dual_citizen = seed_dual_citizens(corp, leader)
        seed_assistant_requests(member)
        seed_ask_claude(admin)
        seed_buyback(admin, member, MEMBER_CHARACTER_ID)
        seed_achievements(admin, member)
        seed_order_with_navy_ship(
            user_primary_character(admin),
            [admin, member, outsider, coordinator, fc],
        )
        seed_order_with_fittings(
            user_primary_character(admin), user_primary_character(member)
        )
        seed_ship_orders(member, fc)
        seed_sourcing(admin, member, fc)

        seed_standings(admin, fc)
        seed_jump_planner(member, cyno_pilots=[fc, admin])
        hoarder = seed_idle_assets(fc)
        seed_tribe_invites(admin)
        seed_mentors(
            admin,
            mentor=fc,
            other_mentor=fitter,
            member=member,
            asking=[scout, hoarder],
            taught=admin,
            applying=leader,
        )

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
                ("joiner", joiner),
                ("fitter", fitter),
                ("scout", scout),
                ("hoarder", hoarder),
                ("leader", leader),
                ("recruiter", recruiter),
                ("two_corps", two_corps),
                ("alt_ceo", alt_ceo),
                ("dual_citizen", dual_citizen),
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


def seed_freight(admin_character_id):
    """A standard route Jita → Amamake, so the freight calculator can price a
    haul, and contracts on it: the queue, and finished ones for History and
    the popular routes. The systems come from migrations."""
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveLocation
    from freight.models import (
        FREIGHT_CONTRACT_TYPE,
        EveFreightRoute,
        FreightContract,
        freight_corporation_id,
    )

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
        min_fee_millions=20,
    )
    EveFreightRoute.objects.create(
        origin_location=ends[1],
        destination_location=ends[0],
        isk_per_m3=450,
        min_fee_millions=20,
    )
    jita, amamake = (end.location_id for end in ends)
    now = timezone.now()
    corporation = EveCorporation.objects.get(corporation_id=23456)
    # status, issuer, from, to, days since issued, volume, reward in millions
    contracts = (
        ("outstanding", admin_character_id, jita, amamake, 2, 120_000, 60),
        ("in_progress", MEMBER_CHARACTER_ID, jita, amamake, 1, 48_000, 24),
        ("finished", MEMBER_CHARACTER_ID, jita, amamake, 4, 12_000, 6),
        ("finished", admin_character_id, jita, amamake, 5, 235_000, 117),
        ("finished", admin_character_id, amamake, jita, 6, 320_000, 160),
    )
    for index, (status, issuer, start, end, days, volume, reward) in enumerate(
        contracts, start=1
    ):
        issued = now - timedelta(days=days)
        FreightContract.objects.create(
            contract_id=378400 + index,
            corporation=corporation,
            type=FREIGHT_CONTRACT_TYPE,
            assignee_id=freight_corporation_id(),
            status=status,
            issuer_id=issuer,
            acceptor_id=None if status == "outstanding" else FC_CHARACTER_ID,
            start_location_id=start,
            end_location_id=end,
            volume=volume,
            collateral=reward * 20_000_000,
            reward=reward * 1_000_000,
            date_issued=issued,
            date_expired=now + timedelta(hours=8),
            date_completed=(
                issued + timedelta(hours=13) if status == "finished" else None
            ),
        )
    # Older ones, so History has a second page. Past the 90 days that popular
    # routes count.
    FreightContract.objects.bulk_create(
        FreightContract(
            contract_id=378300 + index,
            corporation=corporation,
            type=FREIGHT_CONTRACT_TYPE,
            assignee_id=freight_corporation_id(),
            status="finished",
            issuer_id=99000001,
            issuer_name="Bulk Customer",
            acceptor_id=FC_CHARACTER_ID,
            start_location_id=jita,
            end_location_id=amamake,
            volume=1_000 + index,
            reward=1_000_000,
            date_issued=now - timedelta(days=100 + index),
            date_completed=now - timedelta(days=99 + index),
        )
        for index in range(50)
    )


def seed_lp_store():
    """The LP store page's cases, with production prices of Dec 2026.

    Tribal Liberation Force: three deep cap boosters (a large amount is
    blended over them), deep ammo, a thin implant, and a deep offer that needs
    tags. 24th Imperial Crusade: one deep datacore that needs nothing bought.
    State Protectorate: an offer without a Jita price. The Federal Defense
    Union has no offers.
    """
    # pylint: disable=import-outside-toplevel
    from industry.helpers.plan_costing import plan_lp_offer_conversion
    from industry.models import (
        IndustryLoyaltyPoint,
        IndustryLpStoreOffer,
        IndustryLpStoreOfferEconomics,
        IndustryLpStoreOfferRequiredItem,
    )

    tlf, imperial, state = 1000182, 1000179, 1000180
    IndustryLoyaltyPoint.objects.filter(corporation_id=tlf).update(
        default_isk_per_lp=700, allow_sell=True
    )
    # corporation, type, name, LP, ISK, quantity, required item (type, name, quantity,
    # ISK), Jita buy, units sold in 7 and 30 days, needs tags
    offers = (
        (tlf, 32006, "Navy Cap Booster 400", 1000, 1_000_000, 20, (32005, "Cap Booster 400", 20, 126_720), 101_000, 248_502, 1_418_277, False),
        (tlf, 32014, "Navy Cap Booster 800", 2000, 2_000_000, 20, (11289, "Cap Booster 800", 20, 143_500), 192_100, 144_227, 760_988, False),
        (tlf, 41490, "Navy Cap Booster 3200", 8000, 8_000_000, 20, (41489, "Cap Booster 3200", 20, 183_580), 751_700, 76_624, 481_397, False),
        (tlf, 21896, "Republic Fleet EMP M", 1600, 1_600_000, 5000, (193, "EMP M", 5000, 1_140_000), 853, 32_083_233, 115_222_431, False),
        (tlf, 31977, "High-grade Jackal Epsilon", 30000, 30_000_000, 1, (9956, "Social Adaptation Chip - Basic", 1, 4_750_000), 72_000_000, 5, 36, False),
        (tlf, 31900, "Republic Fleet 1600mm Steel Plates", 10000, 4_000_000, 1, (15656, "Amarr Navy Captain Insignia I", 2, 9_000_000), 34_920_000, 3493, 17_647, True),
        (imperial, 20411, "Datacore - High Energy Physics", 250, 250_000, 5, None, 102_000, 240_502, 1_518_039, False),
        (state, 31876, "Caldari Navy Wasp", 5000, 5_000_000, 5, None, None, 5731, 34_377, False),
    )  # fmt: skip
    for number, row in enumerate(offers, start=1):
        corp, type_id, name, lp, isk, quantity, needs, price, *sold, tags = row
        offer = IndustryLpStoreOffer.objects.create(
            offer_id=number,
            corporation_id=corp,
            type_id=type_id,
            lp_cost=lp,
            isk_cost=isk,
            quantity=quantity,
        )
        items_isk = needs[3] if needs else 0
        if needs:
            seed_eve_type(needs[0], needs[1])
            IndustryLpStoreOfferRequiredItem.objects.create(
                offer=offer, type_id=needs[0], quantity=needs[2]
            )
        net = plan_lp_offer_conversion(
            lp_cost=lp,
            isk_cost=isk,
            quantity=quantity,
            market_price_isk=price,
            required_items_isk=items_isk,
            build_plan=None,
            market_side="buy",
        )
        IndustryLpStoreOfferEconomics.objects.create(
            offer=offer,
            esi_offer_id=number,
            corporation_id=corp,
            type_id=type_id,
            type_name=name,
            kind="input",
            lp_cost=lp,
            isk_cost=isk,
            quantity=quantity,
            required_items_summary=f"{needs[1]} x{needs[2]}" if needs else "",
            other_cost=items_isk,
            input_cost_isk=net.input_isk,
            input_freight_isk=net.input_freight.isk,
            jita_buy=price,
            conversion_isk_per_lp_buy=net.net_isk_per_lp,
            volume_7d=sold[0],
            volume_30d=sold[1],
            involves_tag=tags,
            offer_updated_at=timezone.now(),
        )


def seed_market_restock(pilot: User):
    """Market seeding at Amamake Freeport, with production amounts of Dec 2026.

    Eleven modules sell every week and run out within one: ten show, the last
    is folded. A twelfth is well stocked. Of the fits wanted on contract, one
    is up, two sold this month, and one didn't sell. The given pilot has a
    seeding order on its way: an item and a fit. Assah is the deployment.
    """
    # pylint: disable=import-outside-toplevel
    from eveonline.models import EveLocation
    from market.models import (
        EveMarketContract,
        EveMarketContractExpectation,
        EveMarketFittingExpectation,
        EveMarketInferredSale,
        EveMarketItemExpectation,
        EveMarketItemHistory,
        EveMarketItemOrder,
        EveMarketOrderBookSync,
        MarketSeedingOrder,
        MarketSeedingOrderLine,
    )

    now = timezone.now()
    # One home market: the site restocks that one.
    EveLocation.objects.update(market_active=False)
    location = EveLocation.objects.get(location_id=1035000000002)
    location.market_active = True
    location.save()
    EveMarketOrderBookSync.objects.create(
        location=location, last_synced_at=now.replace(hour=3, minute=0)
    )
    # type, name, sold in the slowest week, in the busiest and this week,
    # listed, cheapest listing, Jita average
    items = (
        (2048, "Damage Control II", 742, 1714, 742, 670, 480_000, 365_000),
        (519, "Gyrostabilizer II", 370, 829, 370, 268, 850_000, 700_000),
        (41490, "Navy Cap Booster 3200", 961, 5302, 3159, 1625, 950_000, 801_000),
        (9944, "Magnetic Field Stabilizer II", 265, 696, 265, 75, 875_000, 760_000),
        (5973, "5MN Y-T8 Compact Microwarpdrive", 404, 742, 410, 13, 3_000_000, 434_000),
        (2364, "Heat Sink II", 220, 568, 220, 146, 2_470_000, 805_000),
        (13001, "Small Energy Nosferatu II", 91, 189, 92, 54, 3_500_000, 1_640_000),
        (3138, "Heavy Ion Blaster II", 65, 344, 76, 2, 2_630_000, 2_110_000),
        (3057, "Heavy Pulse Laser II", 88, 267, 107, 93, 3_600_000, 1_550_000),
        (3033, "Small Focused Beam Laser II", 81, 365, 99, 35, 1_100_000, 691_000),
        (2281, "Multispectrum Coating II", 5, 5, 5, 0, None, 230_000),
        (1952, "Sensor Booster II", 85, 448, 85, 900, 1_000_000, 847_000),
    )  # fmt: skip
    for type_id, name, slow, busy, week, listed, cheapest, jita in items:
        seed_eve_type(type_id, name)
        if name.endswith(" II"):
            seed_tech_two(type_id)
        EveMarketInferredSale.objects.bulk_create(
            EveMarketInferredSale(
                location=location,
                item_id=type_id,
                quantity=quantity,
                price=cheapest or jita,
                inferred_at=now - timedelta(days=7 * number + 1),
                reason=EveMarketInferredSale.REASON_PARTIAL_FILL,
            )
            for number, quantity in enumerate([week, busy, *[slow] * 10])
        )
        if listed:
            EveMarketItemOrder.objects.create(
                location=location,
                item_id=type_id,
                quantity=listed,
                price=cheapest,
            )
        EveMarketItemHistory.objects.create(
            region_id=10000002,
            item_id=type_id,
            date=now.date() - timedelta(days=1),
            average=jita,
            highest=jita,
            lowest=jita,
            order_count=1,
            volume=1000,
        )

    def fit(name, ship_id, modules=()):
        return EveFitting.objects.create(
            name=f"[FL33T] {name}",
            ship_id=ship_id,
            description="Market ops e2e fit",
            eft_format="\n".join([f"[Rifter, {name}]", *modules]),
        )

    EveMarketFittingExpectation.objects.create(
        location=location,
        fitting=fit("Archon", 23757, [item[1] for item in items]),
    )
    number = 9_000_000
    fits = {}
    for name, ship_id, sold, listed in (
        ("Pointrunner Vexor", 626, 22, 0),
        ("AC Wolf", 11371, 12, 0),
        ("Bhaalgorn", 17920, 0, 0),
        ("Tackle Slasher", 585, 9, 1),
    ):
        wanted = fits[name] = fit(name, ship_id)
        EveMarketContractExpectation.objects.create(
            location=location, fitting=wanted, quantity=1
        )
        for status, count in (("finished", sold), ("outstanding", listed)):
            for _ in range(count):
                number += 1
                EveMarketContract.objects.create(
                    id=number,
                    status=status,
                    title=wanted.name,
                    price=32_000_000,
                    issuer_external_id=1,
                    location=location,
                    fitting=wanted,
                    match_score=1,
                    completed_at=(
                        now - timedelta(days=2)
                        if status == "finished"
                        else None
                    ),
                )

    doctrine = EveDoctrine.objects.create(
        name="Tackle Slashers", type="non_strategic", description=""
    )
    EveDoctrineFitting.objects.create(
        doctrine=doctrine, fitting=fits["Tackle Slasher"], role="primary"
    )

    # Assah, the deployment only the alliance knows of: 2 of the 45 ships
    # wanted are up, and a tenth of the charges.
    deployment = EveLocation.objects.create(
        location_id=60015176,
        location_name="Assah VI - Paragon Fulfillment Center",
        short_name="Assah",
        solar_system_id=30000048,
        solar_system_name="Assah",
        region_id=10000001,
        is_structure=False,
        audience=EveLocation.AUDIENCE_ALLIANCE,
        deployment_active=True,
        market_active=True,
    )
    # Flown from home too, so it is in both tabs of the doctrine list.
    doctrine.locations.set(
        [EveLocation.objects.get(staging_active=True), deployment]
    )
    wanted = fit("Arty Maelstrom", 24694)
    EveMarketContractExpectation.objects.create(
        location=deployment, fitting=wanted, quantity=45
    )
    # One is an older version of the fit.
    for number, match_score in ((9_100_001, 1), (9_100_002, 0.57)):
        EveMarketContract.objects.create(
            id=number,
            status="outstanding",
            title=wanted.name,
            price=400_000_000,
            issuer_external_id=1,
            location=deployment,
            fitting=wanted,
            match_score=match_score,
        )
    EveMarketItemExpectation.objects.create(
        location=deployment, item_id=41490, quantity=10_000
    )
    EveMarketItemOrder.objects.create(
        location=deployment, item_id=41490, quantity=1000, price=900_000
    )

    order = MarketSeedingOrder.objects.create(
        owner=pilot,
        location=location,
        expires_at=now + timedelta(days=2),
    )
    MarketSeedingOrderLine.objects.create(
        order=order, item_id=9944, quantity=25
    )
    MarketSeedingOrderLine.objects.create(
        order=order,
        fitting=fits["Pointrunner Vexor"],
        quantity=1,
    )


def seed_tech_two(type_id: int):
    """Tech level 2, so the market has more than one tech to filter by."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveDogmaAttribute, EveTypeDogmaAttribute

    from market.helpers.item_classification import DOGMA_TECH_LEVEL_ID

    tech_level, _ = EveDogmaAttribute.objects.get_or_create(
        id=DOGMA_TECH_LEVEL_ID, defaults={"name": "techLevel"}
    )
    EveTypeDogmaAttribute.objects.get_or_create(
        eve_type_id=type_id,
        eve_dogma_attribute=tech_level,
        defaults={"value": 2},
    )


def seed_eve_type(type_id: int, name: str):
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup, EveType

    category, _ = EveCategory.objects.get_or_create(
        id=8, defaults={"name": "Charge", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=76,
        defaults={
            "name": "Capacitor Booster Charge",
            "published": True,
            "eve_category": category,
        },
    )
    EveType.objects.get_or_create(
        id=type_id,
        defaults={"name": name, "eve_group": group, "published": True},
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
    from structures.locations import classify_module, modules_as_json

    def rigs(*names):
        return modules_as_json([classify_module(name) for name in names])

    EveLocation.objects.create(
        location_id=1035000000003,
        location_name="Amamake - E2E Refinery",
        short_name="E2E Refinery",
        solar_system_id=30002537,
        solar_system_name="Amamake",
        is_structure=True,
        type_id=35836,  # Tatara
        fitting=rigs(
            "Standup L-Set Reprocessing Monitor I",
            "Standup L-Set Composite Reactor Efficiency I",
        ),
    )
    # With the refinery: something in every kind of place and three rigs, so
    # the filters of Universe have something to leave out.
    EveLocation.objects.create(
        location_id=1035000000020,
        location_name="Auner - E2E Drydock",
        short_name="E2E Drydock",
        solar_system_id=30002542,
        solar_system_name="Auner",
        is_structure=True,
        type_id=35826,  # Azbel
        fitting=rigs("Standup L-Set Ship Manufacturing Efficiency I"),
    )


def seed_character_roles(admin):
    """The site's roles, and an alt whose roles were filled in from skills."""
    tags = {
        name: EveTag.objects.create(title=title, description=name)
        for name, title in CHARACTER_ROLES
    }
    main = user_primary_character(admin)
    alt = EveCharacter.objects.filter(user=admin).exclude(pk=main.pk).first()
    for character, name in (
        (main, "dps"),
        (main, "support"),
        (alt, "logistics"),
        (alt, "dread"),
    ):
        EveCharacterTag.objects.create(character=character, tag=tags[name])
    alt.roles_set_by = EveCharacter.RolesSetBy.SKILLS
    alt.save()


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


def seed_navy_and_open():
    """Warzone Phoons, which has a Navy variant, at two stagings: Navy at the
    home one, Open at Assah."""
    # pylint: disable-next=import-outside-toplevel
    from eveonline.models import EveLocation

    home = EveLocation.objects.filter(staging_active=True).first()
    forward = EveLocation.objects.get(short_name="Assah")
    for staging in (home, forward):
        staging.fleets_active = True
        staging.save(update_fields=["fleets_active"])
    typhoons, _ = make_typhoons(
        name="Warzone Phoons",
        default_variants={str(home.pk): "navy", str(forward.pk): "open"},
    )
    typhoons.locations.set([home, forward])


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


def seed_opened_fit(corp: EveCorporation) -> User:
    """A Brutix Navy Issue fit that is over on CPU for the pilot's main and
    fits their alt, two of them for sale, and pilots who fly the hull. The
    site's static data is the capability tests' subset."""
    # pylint: disable=import-outside-toplevel
    from capabilities.tests.helpers import (
        all_skills_at,
        fixture_eft,
        fixture_sde,
        store_fixture_snapshot,
    )
    from eveonline.models import (
        EveCharacterKillmail,
        EveCharacterKillmailAttacker,
        EveCharacterSkill,
        EveLocation,
    )
    from market.models import EveMarketContract

    store_fixture_snapshot()
    ship_id = fixture_sde().resolve("Brutix Navy Issue")
    fitting = EveFitting.objects.create(
        name="[NVY] Rail Links Brutix",
        ship_id=ship_id,
        description="Flies behind the fleet and keeps its links running.",
        # What it was before seed_fit_history changes it.
        eft_format=fixture_eft("links_brutix_navy")
        .replace("Warp Disruptor II", "Stasis Webifier II")
        .replace("Paste x150", "Paste x100"),
    )
    fitting.set_tag_slugs(
        ["fleet_composition", "small_gang", "command_bursts"]
    )
    for module, substitute in (
        ("Warp Disruptor II", "Warp Scrambler II"),
        (
            "Multispectrum Energized Membrane II",
            "Compact Multispectrum Energized Membrane",
        ),
    ):
        ids = [fixture_sde().resolve(name) for name in (module, substitute)]
        for type_id, name in zip(ids, (module, substitute)):
            seed_eve_type(type_id, name)
        EveFittingModuleSubstitution.objects.create(
            fitting=fitting,
            preferred_module_id=ids[0],
            substitute_module_id=ids[1],
        )
    user = User.objects.create(id=FITTER_ID, username="Fitter")
    DiscordUser.objects.create(
        id=900000000000000000 + user.id, user=user, discord_tag="Fitter#0"
    )
    cpu_management = fixture_sde().resolve("CPU Management")
    for character_id, name, cpu in (
        (FITTER_CHARACTER_ID, "Fitter Main", 4),
        (FITTER_CHARACTER_ID + 1, "Fitter Alt", 5),
    ):
        character = EveCharacter.objects.create(
            character_id=character_id, character_name=name
        )
        testdata.setup_char(character, corp, user)
        character.save()
        EveCharacterSkill.objects.bulk_create(
            EveCharacterSkill(
                character=character,
                skill_id=skill_id,
                skill_name=str(skill_id),
                skill_level=cpu if skill_id == cpu_management else level,
                skill_points=0,
            )
            for skill_id, level in all_skills_at(fixture_sde(), 5).items()
        )
        if cpu == 4:
            set_primary_character(user, character)

    doctrine = EveDoctrine.objects.create(
        name="Rail Links", type="non_strategic", description=""
    )
    EveDoctrineFitting.objects.create(
        doctrine=doctrine, fitting=fitting, role="primary"
    )
    home = EveLocation.objects.filter(staging_active=True).first()
    for number, price in enumerate((310_000_000, 295_000_000)):
        EveMarketContract.objects.create(
            id=880000 + number,
            title=fitting.name,
            price=price,
            status="outstanding",
            issuer_external_id=1,
            location=home,
            fitting=fitting,
        )
    for number in range(3):
        mail = EveCharacterKillmail.objects.create(
            id=3802000 + number,
            killmail_id=3802000 + number,
            killmail_hash="x",
            killmail_time=timezone.now() - timedelta(days=number + 1),
            solar_system_id=30002538,
            ship_type_id=587,
            victim_character_id=1,
            attackers="[]",
            items="[]",
            character=character,
        )
        EveCharacterKillmailAttacker.objects.create(
            killmail=mail,
            character_id=character.character_id,
            alliance_id=ALLIANCE_ID,
            ship_type_id=ship_id,
        )
    update_affiliation(user.id)
    seed_fit_history(fitting, user, fixture_eft("links_brutix_navy"))
    return user


def seed_fit_history(fitting: EveFitting, user: User, eft_format: str):
    """Two changes today, cargo by nobody we know and then a module by the
    pilot, to a fit from before the history was kept (#3993)."""
    # pylint: disable=import-outside-toplevel
    from eveuniverse.models import EveCategory, EveGroup, EveType
    from fittings.revisions import changing

    category, _ = EveCategory.objects.get_or_create(
        id=7, defaults={"name": "Module", "published": True}
    )
    group, _ = EveGroup.objects.get_or_create(
        id=52,
        defaults={
            "name": "Warp Scrambler",
            "published": True,
            "eve_category": category,
        },
    )
    EveType.objects.filter(name="Warp Disruptor II").update(eve_group=group)
    with changing(None, "system"):
        fitting.eft_format = eft_format.replace(
            "Warp Disruptor II", "Stasis Webifier II"
        )
        fitting.save()
    with changing(user, "direct", note="Long point for the links."):
        fitting.eft_format = eft_format
        fitting.save()
    EveFitting.objects.filter(pk=fitting.pk).update(
        created_at=datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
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
            guild_id=CHANNEL_GUILD_ID,
            name="E2E Channel Server",
            # Invites and Kick Members, which nothing there uses (#4210).
            bot_permissions=VIEW_CHANNEL
            | CREATE_INSTANT_INVITE
            | KICK_MEMBERS,
            roles_checked_at=timezone.now(),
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


def seed_shared_server():
    """A corporation that added "E2E Channel Posts" to its Discord, which
    hasn't answered yet (#4236)."""
    corporation = EveCorporation.objects.create(
        corporation_id=SHARED_CORPORATION_ID,
        name="E2E Shared Discord",
        discord_guild=DiscordGuild.objects.create(
            guild_id=SHARED_GUILD_ID,
            name="E2E Shared Server",
            bot_permissions=VIEW_CHANNEL | MANAGE_ROLES,
            can_manage_roles=True,
            roles=[
                {"id": str(role_id), "name": name, "assignable": True}
                for role_id, name in (
                    (97001, "Ours"),
                    (97002, "Friends"),
                    (97003, "Haulers"),
                )
            ],
            roles_checked_at=timezone.now(),
            member_policy=DiscordGuild.MEMBER_POLICY_CORPORATION,
        ),
        discord_bot_status=EveCorporation.DISCORD_BOT_OK,
    )
    DiscordGuildCorporation.objects.create(
        guild=corporation.discord_guild,
        corporation=EveCorporation.objects.get(
            corporation_id=CHANNEL_CORPORATION_ID
        ),
        role_id=97002,
    )


def seed_ally_server(campaign: Campaign, linked_by: User):
    """An ally's server the campaign forwards to, where the bot still has
    Administrator (#4210)."""
    DiscordGuild.objects.create(
        guild_id=ALLY_GUILD_ID,
        name="E2E Ally Server",
        bot_permissions=ADMINISTRATOR,
        bot_is_administrator=True,
    )
    CampaignDiscordLink.objects.create(
        campaign=campaign,
        guild_id=ALLY_GUILD_ID,
        guild_name="E2E Ally Server",
        linked_by=linked_by,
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
