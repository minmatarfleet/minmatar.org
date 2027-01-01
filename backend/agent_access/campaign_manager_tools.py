"""What a campaign's managers do through their assistant (#3850).

Every one saves with the website's own endpoint function, and starts by
reading the campaign's settings with the site's: whoever may not open them
there gets the same refusal. An undisclosed campaign answers like one that
doesn't exist, to its managers too.

Left to a person on the site: disclosing a campaign and what coordinators
see, taking a structure, side, area or doctrine off, the Discord servers and
which Discord role a campaign role is, phases and notices, allied fleets and
their SRP, and payout and discount codes.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from datetime import timezone as zone
from typing import Callable

from django.db.models import Q

from campaigns.constants import RESERVED_SLUGS
from campaigns.endpoints.delete_content import detach_content
from campaigns.endpoints.delete_coordinator import remove_coordinator
from campaigns.endpoints.delete_role_member import remove_role_member
from campaigns.endpoints.delete_system import retire_system
from campaigns.endpoints.get_content import get_content
from campaigns.endpoints.get_roles import get_roles
from campaigns.endpoints.get_settings import get_settings
from campaigns.endpoints.manage import (
    accept_week_target,
    attach_structure,
    attach_structure_timer,
    create_campaign,
    patch_system,
    propose_week,
    set_commander_order,
)
from campaigns.endpoints.patch_fitting import toggle_fitting
from campaigns.endpoints.patch_settings import patch_campaign
from campaigns.endpoints.post_content import attach_content
from campaigns.endpoints.post_coordinator import invite_coordinator
from campaigns.endpoints.post_doctrine import attach_doctrine
from campaigns.endpoints.post_fitting import add_fitting
from campaigns.endpoints.post_order_publish import publish_commander_order
from campaigns.endpoints.post_role_member import add_role_member
from campaigns.endpoints.post_system import add_system
from campaigns.endpoints.put_content_pin import pin_content
from campaigns.endpoints.schemas import (
    CampaignContentRequest,
    CampaignCoordinatorInvite,
    CampaignCreateRequest,
    CampaignDoctrineAttach,
    CampaignFittingToggle,
    CampaignPatchRequest,
    CampaignPinRequest,
    CampaignRoleAdd,
    CampaignSystemPatch,
    CommanderOrderRequest,
    FittingAddRequest,
    StructureAttachRequest,
    SystemAddRequest,
    TimerAttachRequest,
    WeekTargetPatch,
)
from campaigns.models import (
    Campaign,
    CampaignKind,
    CampaignRoleKind,
    CampaignStatus,
    CampaignStructure,
    CampaignWeekTarget,
    SystemGoal,
    SystemPriority,
    SystemRole,
)
from campaigns.services import coordinators
from eveuniverse.models import EveSolarSystem
from feed.models import FeedMonitoredSystem
from groups.helpers.feature_access import can_use_feature
from manage_hub.assistant_actions import SUPERUSERS
from manage_hub.assistant_requests import THE_PILOT
from posts.models import EvePost
from structures.models import EveStructureTimer

from . import site_calls
from .arguments import EVE_TIME, choice_of, eve_time, misfit, need
from .arguments import text, whole_id
from .campaign_tools import SLUG
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused
from .trial import tried
from .wording import WRITTEN_NOTE, amount, listed, one_line, said, shown

STATUS = dict(CampaignStatus.choices)


def _settings(user, args: dict) -> dict:
    """The campaign as its Settings tab has it, or the site's refusal."""
    if site_calls.undisclosed_campaign(args["slug"]):
        raise SiteRefused(site_calls.NOT_FOUND)
    return site_calls.call(user, get_settings, slug=args["slug"])


def _changing(
    user,
    args: dict,
    target: str,
    save: Callable[[], object],
    words: Callable[[dict], str],
    **more,
) -> Plan:
    """A plan whose words come from the settings, before and after."""

    def now() -> str:
        return words(_settings(user, args))

    return Plan(
        target=target,
        before=now(),
        after=tried(save, now),
        save=save,
        now=now,
        **more,
    )


def _patch(user, args: dict, **fields) -> Callable[[], None]:
    def save() -> None:
        site_calls.call(
            user,
            patch_campaign,
            slug=args["slug"],
            payload=CampaignPatchRequest(**fields),
        )

    return save


# Name, description and dates ----------------------------------------------


def _shown_time(value: str) -> str:
    return f"{datetime.fromisoformat(value):{EVE_TIME}}"


def _dates(row: dict) -> str:
    return (
        f"{_shown_time(row['start_at'])} to {_shown_time(row['end_at'])}, "
        "EVE time"
    )


def _time(args: dict, name: str) -> datetime | None:
    if name not in args:
        return None
    return eve_time(args[name], name).replace(tzinfo=zone.utc)


def _plan_rename(user, args: dict, row: dict) -> Plan:
    name = one_line(need(args, "name", "rename"))
    return _changing(
        user,
        args,
        f"The name of {row['name']}",
        _patch(user, args, name=name),
        lambda now: now["name"],
        about={"effect": "Its address and donation tag stay the same."},
        text=name,
    )


def _plan_describe(user, args: dict, row: dict) -> Plan:
    fields = {}
    if "tagline" in args:
        fields["tagline"] = one_line(args["tagline"])
    if "description" in args:
        fields["description_md"] = args["description"].strip()
    if not fields:
        raise misfit("describe needs tagline or description.")

    def words(now: dict) -> str:
        return (
            f"tagline: {now['tagline'] or 'none'}; description: "
            f"{shown(now['description_md']) or 'none'}"
        )

    return _changing(
        user,
        args,
        f"The description of {row['name']}",
        _patch(user, args, **fields),
        words,
        about={"note": WRITTEN_NOTE},
        text="\n".join(fields.values()),
        old={
            "tagline": row["tagline"],
            "description_md": row["description_md"],
        },
    )


# A date nearer than this would start or close the campaign, in effect.
NOTICE = timedelta(days=1)


def _refuse_a_start_or_close(row: dict, start, end) -> None:
    """The site starts a scheduled campaign at its start and closes a live
    one at its end. That is `change_campaign_status`'s to ask for."""
    soonest = datetime.now(zone.utc) + NOTICE
    if (
        row["status"] == CampaignStatus.SCHEDULED
        and start is not None
        and start <= soonest
    ):
        raise misfit(
            "A new start must be at least a day away: the campaign goes live "
            "by itself at its start. A sooner one is set on the site."
        )
    if (
        row["status"]
        in (
            CampaignStatus.SCHEDULED,
            CampaignStatus.ACTIVE,
            CampaignStatus.PAUSED,
        )
        and end is not None
        and end <= soonest
    ):
        raise misfit(
            "A new end must be at least a day away: the campaign closes by "
            "itself at its end. Use change_campaign_status to close it now."
        )


def _plan_dates(user, args: dict, row: dict) -> Plan:
    start, end = _time(args, "start"), _time(args, "end")
    if start is None and end is None:
        raise misfit("move_dates needs start or end.")
    _refuse_a_start_or_close(row, start, end)
    return _changing(
        user,
        args,
        f"The dates of {row['name']}",
        _patch(user, args, start_at=start, end_at=end),
        _dates,
        about={
            "effect": "Kills count between these dates. A scheduled "
            "campaign goes live at its start, and a live one closes at its "
            "end."
        },
    )


DETAIL_PLANS = {
    "rename": _plan_rename,
    "describe": _plan_describe,
    "move_dates": _plan_dates,
}
DETAILS = {
    "rename": Action(
        ("Did the pilot give this exact name?",),
        RIGHT_AWAY,
    ),
    "describe": Action(
        ("Has the pilot read the new text, and agreed to it?",), RIGHT_AWAY
    ),
    "move_dates": Action(
        (
            "Who decided on the new dates?",
            "Are the times in EVE time?",
        ),
        RIGHT_AWAY,
    ),
}


# The plan: systems --------------------------------------------------------

GOALS, ROLES, PRIORITIES = (
    dict(SystemGoal.choices),
    dict(SystemRole.choices),
    dict(SystemPriority.choices),
)
SYSTEM_FIELDS = ("goal", "role", "priority")
OFF_PLAN = "not in the campaign"


def _system_words(row: dict, solar_system_id: int) -> str:
    for system in row["systems"]:
        if system["solar_system_id"] == solar_system_id:
            if system["retired"]:
                return OFF_PLAN
            return said(
                {
                    "goal": GOALS.get(system["goal"], system["goal"]),
                    "role": ROLES.get(system["role"], system["role"]),
                    "priority": PRIORITIES.get(
                        system["priority"], system["priority"]
                    ),
                    "warzone objective": (
                        "yes" if system["is_fw_objective"] else "no"
                    ),
                }
            )
    return OFF_PLAN


def _theirs(row: dict, wanted: str) -> dict:
    """One of the campaign's systems, by name."""
    return one_match(
        "system",
        wanted,
        {
            str(system["solar_system_id"]): (system["name"], system)
            for system in row["systems"]
            if not system["retired"]
        },
    )


def _plan_add_system(user, args: dict, row: dict) -> Plan:
    wanted = one_line(need(args, "system", "add_system"))
    found = FeedMonitoredSystem.objects.filter(name__iexact=wanted).first()
    if found is None:
        known = EveSolarSystem.objects.filter(name__iexact=wanted).first()
        raise SiteRefused(
            f"{known.name} is not a warzone system the feed watches."
            if known
            else f"We don't know a system named “{wanted[:40]}”."
        )
    number = int(found.solar_system_id)
    if _system_words(row, number) != OFF_PLAN:
        raise misfit(f"{found.name} is in the campaign. Use change_system.")
    payload = SystemAddRequest(
        solar_system_id=number,
        **{name: args[name] for name in SYSTEM_FIELDS if name in args},
    )
    return _changing(
        user,
        args,
        f"{found.name} in {row['name']}",
        lambda: site_calls.call(
            user, add_system, slug=args["slug"], payload=payload
        ),
        lambda now: _system_words(now, number),
        about={"effect": "Kills there count for the campaign from now on."},
    )


def _plan_change_system(user, args: dict, row: dict) -> Plan:
    system = _theirs(row, need(args, "system", "change_system"))
    fields = {name: args[name] for name in SYSTEM_FIELDS if name in args}
    if "warzone_objective" in args:
        fields["is_fw_objective"] = args["warzone_objective"]
    if not fields:
        raise misfit(
            "change_system needs goal, role, priority or warzone_objective."
        )
    return _changing(
        user,
        args,
        f"{system['name']} in {row['name']}",
        lambda: site_calls.call(
            user,
            patch_system,
            slug=args["slug"],
            system_id=system["id"],
            payload=CampaignSystemPatch(**fields),
        ),
        lambda now: _system_words(now, system["solar_system_id"]),
    )


def _plan_retire_system(user, args: dict, row: dict) -> Plan:
    system = _theirs(row, need(args, "system", "retire_system"))
    return _changing(
        user,
        args,
        f"{system['name']} in {row['name']}",
        lambda: site_calls.call(
            user, retire_system, slug=args["slug"], system_id=system["id"]
        ),
        lambda now: _system_words(now, system["solar_system_id"]),
        about={
            "effect": "New kills there stop counting. What was counted "
            "stays, and add_system brings it back."
        },
    )


# The plan: structures -----------------------------------------------------

STRUCTURE_TYPES = dict(EveStructureTimer.type_choices)


def _structure_words(row: CampaignStructure | None) -> str:
    if row is None:
        return OFF_PLAN
    return said(
        {
            "structure": STRUCTURE_TYPES.get(
                row.structure_type, row.structure_type
            ),
            "system": row.system_name,
            "corporation": row.corporation_name,
            "alliance": row.alliance_name,
            "state": row.get_status_display(),
            "reinforced to": (
                ""
                if row.reinforce_hour is None
                else f"{row.reinforce_hour:02d}:00 EVE time"
            ),
            "fit": "saved with it" if row.fitting else "",
        }
    )


def _structure_plan(row, name, save, find, **more) -> Plan:
    def now() -> str:
        return _structure_words(find())

    before = now()
    if before != OFF_PLAN:
        raise misfit(f"{name} is in the campaign already.")
    return Plan(
        target=f"{name} in {row['name']}",
        before=before,
        after=tried(save, now),
        save=save,
        now=now,
        about={
            "effect": "The campaign's Discord channels for new structures "
            "and timers are told. Its system joins the campaign too, unless "
            "the owner was confirmed as no enemy."
        },
        **more,
    )


def _plan_add_structure(user, args: dict, row: dict) -> Plan:
    name = one_line(need(args, "structure", "add_structure"))
    system = one_line(need(args, "system", "add_structure"))
    kind = need(args, "structure_type", "add_structure")
    payload = StructureAttachRequest(
        name=name,
        structure_type=kind,
        system_name=system,
        corporation_name=one_line(args.get("corporation", "")),
        alliance_name=one_line(args.get("alliance", "")),
        fitting=args.get("fitting", "").strip(),
        reinforce_hour=args.get("reinforce_hour"),
        confirm_not_enemy=args.get("not_an_enemy", False),
    )

    def save() -> None:
        site_calls.call(
            user, attach_structure, slug=args["slug"], payload=payload
        )

    return _structure_plan(
        row,
        name,
        save,
        lambda: CampaignStructure.objects.filter(
            campaign__slug=args["slug"],
            name__iexact=name,
            structure_type=kind,
            system_name__iexact=system,
        ).first(),
        text="\n".join(
            (
                name,
                payload.corporation_name,
                payload.alliance_name,
                payload.fitting,
            )
        ),
    )


def _plan_add_timer(user, args: dict, row: dict) -> Plan:
    if "timer_id" not in args:
        raise misfit("add_timer needs timer_id, from list_timers.")
    number = args["timer_id"]
    rows = CampaignStructure.objects.filter(
        campaign__slug=args["slug"], timer_id=number
    )

    def save() -> None:
        site_calls.call(
            user,
            attach_structure_timer,
            slug=args["slug"],
            payload=TimerAttachRequest(timer_id=number),
        )

    # The site's refusal first: the name of a timer this pilot can't see
    # must not come with it.
    tried(save, lambda: "")
    timer = EveStructureTimer.objects.get(pk=number)
    name = timer.name
    if (
        not rows.exists()
        and CampaignStructure.objects.filter(
            campaign__slug=args["slug"],
            name=name,
            structure_type=timer.type,
            system_name__iexact=timer.system_name,
        ).exists()
    ):
        raise misfit(
            f"The campaign has {name} already, without this timer. Adding it "
            "would write over what is known about it, so that is done on "
            "the site."
        )
    return _structure_plan(row, name, save, rows.first)


# The plan: ships ----------------------------------------------------------


def _fits_words(row: dict) -> str:
    return (
        ", ".join(
            fit["name"] + ("" if fit["enabled"] else " (hidden)")
            for fit in row["fittings"]
        )
        or "no fits"
    )


def _plan_add_doctrine(user, args: dict, row: dict) -> Plan:
    if "doctrine_id" not in args:
        raise misfit("add_doctrine needs doctrine_id, from list_doctrines.")
    number = args["doctrine_id"]

    def words(now: dict) -> str:
        names = [
            doctrine["name"]
            for doctrine in now["doctrines"]
            if doctrine["doctrine_id"] == number
        ]
        return (
            f"{names[0]}; {_fits_words(now)}"
            if names
            else (f"not attached; {_fits_words(now)}")
        )

    return _changing(
        user,
        args,
        f"A doctrine of {row['name']}, and its fits",
        lambda: site_calls.call(
            user,
            attach_doctrine,
            slug=args["slug"],
            payload=CampaignDoctrineAttach(doctrine_id=number),
        ),
        words,
    )


def _fit_words(row: dict, fitting_id: int) -> str:
    for fit in row["fittings"]:
        if fit["fitting_id"] == fitting_id:
            return said(
                {
                    "fit": fit["name"],
                    "role": fit["role_label"],
                    "SRP": "yes" if fit["srp_eligible"] else "no",
                    "on the page": "yes" if fit["enabled"] else "no",
                }
            )
    return OFF_PLAN


def _fitting_id(args: dict, verb: str) -> int:
    if "fitting_id" not in args:
        raise misfit(f"{verb} needs fitting_id.")
    return args["fitting_id"]


def _plan_add_fit(user, args: dict, row: dict) -> Plan:
    number = _fitting_id(args, "add_fit")
    if _fit_words(row, number) != OFF_PLAN:
        raise misfit("That fit is in the campaign. Use show_fit or hide_fit.")
    role = one_line(args.get("fit_role", ""))
    return _changing(
        user,
        args,
        f"A fit in {row['name']}",
        lambda: site_calls.call(
            user,
            add_fitting,
            slug=args["slug"],
            payload=FittingAddRequest(fitting_id=number, role_label=role),
        ),
        lambda now: _fit_words(now, number),
        text=role,
    )


def _plan_show_fit(user, args: dict, row: dict) -> Plan:
    action = args["action"]
    number = _fitting_id(args, action)
    ids = [f["id"] for f in row["fittings"] if f["fitting_id"] == number]
    if not ids:
        raise misfit("That fit isn't in the campaign. Use add_fit.")
    return _changing(
        user,
        args,
        f"A fit in {row['name']}",
        lambda: site_calls.call(
            user,
            toggle_fitting,
            slug=args["slug"],
            row_id=ids[0],
            payload=CampaignFittingToggle(enabled=action == "show_fit"),
        ),
        lambda now: _fit_words(now, number),
    )


# The plan: posts ----------------------------------------------------------


def _refuse_a_hidden_post(post_id: int) -> None:
    """A post of a campaign nobody sees yet answers like no post at all."""
    if (
        EvePost.objects.filter(pk=post_id)
        .filter(
            Q(campaign__undisclosed=True)
            | Q(campaign__status=CampaignStatus.DRAFT)
        )
        .exists()
    ):
        raise SiteRefused("Only a published post can be attached")


def _plan_post(user, args: dict, row: dict) -> Plan:
    action, slug = args["action"], args["slug"]
    if "post_id" not in args and action != "unpin_post":
        raise misfit(f"{action} needs post_id, from the posts section.")
    number = args.get("post_id")

    def save() -> None:
        if action == "add_post":
            site_calls.call(
                user,
                attach_content,
                slug=slug,
                payload=CampaignContentRequest(post_id=number),
            )
        elif action == "remove_post":
            site_calls.call(user, detach_content, slug=slug, post_id=number)
        else:
            site_calls.call(
                user,
                pin_content,
                slug=slug,
                payload=CampaignPinRequest(post_id=number),
            )

    def now() -> str:
        content = site_calls.call(user, get_content, slug=slug)
        first = content["pinned_post_id"]
        return (
            "; ".join(
                f"“{post['title']}”"
                + (" (first)" if post["post_id"] == first else "")
                for post in content["attached"]
            )
            or "no posts"
        )

    if action == "unpin_post":
        number = None
    if action == "add_post":
        _refuse_a_hidden_post(number)
    return Plan(
        target=f"The posts of {row['name']}",
        before=now(),
        after=tried(save, now),
        save=save,
        now=now,
        about={"note": WRITTEN_NOTE},
    )


# The plan: week targets ---------------------------------------------------

METRICS = dict(CampaignWeekTarget.Metric.choices)


def _target_words(target: dict) -> str:
    return (
        f"{target['system']}, {METRICS.get(target['metric'], '').lower()}: "
        f"{amount(target['target'])}"
        + (" (proposed)" if target["proposed"] else "")
    )


def _plan_propose(user, args: dict, row: dict) -> Plan:
    return _changing(
        user,
        args,
        f"This week's targets of {row['name']}",
        lambda: site_calls.call(user, propose_week, slug=args["slug"]),
        lambda now: "; ".join(map(_target_words, now["week_targets"]))
        or "no targets",
        about={"effect": "Targets a manager accepted stay as they are."},
    )


def _plan_target(user, args: dict, row: dict) -> Plan:
    wanted = args.get("target_id")
    found = [t for t in row["week_targets"] if t["id"] == wanted]
    if not found:
        raise misfit(
            "set_target needs target_id, from week_targets in the settings "
            "section of get_campaign."
        )
    wanted_amount = args.get("target", found[0]["target"])
    return _changing(
        user,
        args,
        f"A target of {row['name']} this week",
        lambda: site_calls.call(
            user,
            accept_week_target,
            slug=args["slug"],
            target_id=wanted,
            payload=WeekTargetPatch(target=wanted_amount),
        ),
        lambda now: next(
            (
                _target_words(t)
                for t in now["week_targets"]
                if t["id"] == wanted
            ),
            "gone",
        ),
    )


PLAN_PLANS = {
    "add_system": _plan_add_system,
    "change_system": _plan_change_system,
    "retire_system": _plan_retire_system,
    "add_structure": _plan_add_structure,
    "add_timer": _plan_add_timer,
    "add_doctrine": _plan_add_doctrine,
    "add_fit": _plan_add_fit,
    "show_fit": _plan_show_fit,
    "hide_fit": _plan_show_fit,
    "add_post": _plan_post,
    "remove_post": _plan_post,
    "pin_post": _plan_post,
    "unpin_post": _plan_post,
    "propose_targets": _plan_propose,
    "set_target": _plan_target,
}
PLAN = {
    name: Action(
        (
            "What did the campaign's managers decide?",
            *(
                ("How do we know the structure and its owner?",)
                if name in ("add_structure", "add_timer")
                else ()
            ),
        ),
        RIGHT_AWAY,
    )
    for name in PLAN_PLANS
}


# The commander's order ----------------------------------------------------


def _order_words(row: dict) -> str:
    text_now = row["commander_order_text"]
    if not text_now:
        return "no order"
    state = "draft" if row["commander_order_is_draft"] else "published"
    return f"{state}: {shown(text_now)}"


def _plan_write_order(user, args: dict) -> Plan:
    row = _settings(user, args)
    order = one_line(need(args, "text", "write"))
    published = (
        row["commander_order_text"] and not row["commander_order_is_draft"]
    )
    return _changing(
        user,
        args,
        f"The commander's order of {row['name']}",
        lambda: site_calls.call(
            user,
            set_commander_order,
            slug=args["slug"],
            payload=CommanderOrderRequest(text=order, draft=True),
        ),
        _order_words,
        about={
            "effect": (
                "Pilots stop seeing the order that is published now, until "
                "this one is published."
                if published
                else "Only managers see it until it is published."
            ),
            "note": WRITTEN_NOTE,
        },
        text=order,
    )


def _plan_publish_order(user, args: dict) -> Plan:
    row = _settings(user, args)
    return _changing(
        user,
        args,
        f"The commander's order of {row['name']}",
        lambda: site_calls.call(
            user, publish_commander_order, slug=args["slug"]
        ),
        _order_words,
        about={
            "effect": "Every pilot in the campaign reads it.",
            "note": WRITTEN_NOTE,
        },
    )


WRITE_ORDER = {
    "write": Action(
        ("Has the pilot read this order, and agreed to it?",), RIGHT_AWAY
    )
}
PUBLISH_ORDER = {
    "publish": Action(
        ("Has the pilot read the order as it is now?",),
        approver=THE_PILOT,
    )
}


# People -------------------------------------------------------------------

ROLE_KINDS = dict(CampaignRoleKind.choices)


def _people(rows: list[dict]) -> str:
    return ", ".join(sorted(r["character_name"] for r in rows)) or "nobody"


def _plan_coordinator(user, args: dict, row: dict) -> Plan:
    """Not a trial: an invite tells the character's owner."""
    name = one_line(need(args, "character", args["action"]))
    there = {r["character_name"].casefold(): r for r in row["coordinators"]}
    if args["action"] == "invite_coordinator":
        name = _exact_name(name)
        after = _people(
            [
                *(r for k, r in there.items() if k != name.casefold()),
                {"character_name": name},
            ]
        )
        effect = (
            "They are told on Discord and by EVE mail, or by EVE mail alone "
            "when they aren't on the site."
        )

        def save() -> None:
            site_calls.call(
                user,
                invite_coordinator,
                slug=args["slug"],
                payload=CampaignCoordinatorInvite(character_name=name),
            )

    else:
        found = there.get(name.casefold())
        if found is None:
            raise misfit(f"{name} doesn't coordinate this campaign.")
        after = _people([r for r in there.values() if r is not found])
        effect = "The Discord servers they linked are unlinked too."

        def save() -> None:
            site_calls.call(
                user,
                remove_coordinator,
                slug=args["slug"],
                coordinator_id=found["id"],
            )

    def now() -> str:
        return _people(_settings(user, args)["coordinators"])

    return Plan(
        target=f"The coordinators of {row['name']}",
        before=_people(row["coordinators"]),
        after=after,
        save=save,
        now=now,
        about={"effect": effect},
    )


def _exact_name(name: str) -> str:
    try:
        return coordinators.lookup(name)["character_name"]
    except coordinators.NotFound as e:
        raise SiteRefused("No character has that exact name.") from e


def _plan_role(user, args: dict, row: dict) -> Plan:
    """Not a trial: the site tells Discord, and the character's owner."""
    kind = need(args, "role", args["action"])
    name = one_line(need(args, "character", args["action"]))

    def members() -> list[dict]:
        roles = site_calls.call(user, get_roles, slug=args["slug"])["roles"]
        return next(r["members"] for r in roles if r["kind"] == kind)

    def named(rows: list[dict]) -> str:
        return (
            ", ".join(
                sorted(r["character_name"] or r["discord_name"] for r in rows)
            )
            or "nobody"
        )

    there = members()
    found = [
        r for r in there if r["character_name"].casefold() == name.casefold()
    ]
    if args["action"] == "add_role_member":
        name = _exact_name(name)
        after = named(there if found else [*there, {"character_name": name}])
        effect = (
            "They get the Discord role once their Discord is linked, and "
            "are told, by EVE mail when they aren't on the site."
        )

        def save() -> None:
            site_calls.call(
                user,
                add_role_member,
                slug=args["slug"],
                kind=kind,
                payload=CampaignRoleAdd(character_name=name),
            )

    else:
        if len(found) != 1:
            raise misfit(
                f"{name} is {'more than once' if found else 'not'} on that "
                "role's list. Change it on the site."
            )
        after = named([r for r in there if r is not found[0]])
        effect = "They lose the role on the campaign's Discord server too."

        def save() -> None:
            site_calls.call(
                user,
                remove_role_member,
                slug=args["slug"],
                kind=kind,
                member_id=found[0]["id"],
            )

    return Plan(
        target=f"The {ROLE_KINDS[kind]} role of {row['name']}",
        before=named(there),
        after=after,
        save=save,
        now=lambda: named(members()),
        about={"effect": effect},
    )


PEOPLE_PLANS = {
    "invite_coordinator": _plan_coordinator,
    "remove_coordinator": _plan_coordinator,
    "add_role_member": _plan_role,
    "remove_role_member": _plan_role,
}
PEOPLE = {
    name: Action(
        (
            "Who decided this?",
            "Is this the exact character?",
        ),
        approver=SUPERUSERS,
    )
    for name in PEOPLE_PLANS
}


# Status -------------------------------------------------------------------

# From which statuses an action works, what it makes, and what follows.
STATUS_MOVES = {
    "go_live": (
        (CampaignStatus.DRAFT,),
        CampaignStatus.SCHEDULED,
        "Every pilot sees it. It starts by itself at its start.",
    ),
    "pause": (
        (CampaignStatus.ACTIVE,),
        CampaignStatus.PAUSED,
        "Kills still count, without weekly targets, orders and awards.",
    ),
    "resume": (
        (CampaignStatus.PAUSED,),
        CampaignStatus.ACTIVE,
        "Weekly targets and orders come back.",
    ),
    "close": (
        (
            CampaignStatus.SCHEDULED,
            CampaignStatus.ACTIVE,
            CampaignStatus.PAUSED,
        ),
        CampaignStatus.COMPLETED,
        "Nothing more counts for it. Planned fleets of allied FCs who can no "
        "longer host are cancelled.",
    ),
}


def _plan_move(user, args: dict) -> Plan:
    row, action = _settings(user, args), args["action"]
    starts, becomes, effect = STATUS_MOVES[action]
    if row["status"] not in (*starts, becomes):
        raise misfit(
            f"{row['name']} is {STATUS[row['status']].lower()}. {action} "
            f"works on one that is "
            f"{' or '.join(STATUS[s].lower() for s in starts)}."
        )
    return _changing(
        user,
        args,
        f"{row['name']}",
        _patch(user, args, status=str(becomes)),
        lambda now: f"{STATUS[now['status']].lower()}, {_dates(now)}",
        about={"effect": effect},
    )


def _plan_hide(user, args: dict) -> Plan:
    row = _settings(user, args)
    seen = "every pilot who sees campaigns sees it"
    unseen = (
        "only its managers and coordinators see it, and its battle reports "
        "lose their titles for good"
    )
    hidden: list[bool] = []

    def save() -> None:
        _patch(user, args, undisclosed=True)()
        hidden[:] = [True]

    return Plan(
        target=f"Who sees {row['name']}",
        before=seen,
        after=unseen,
        save=save,
        now=lambda: (
            unseen
            if hidden and site_calls.undisclosed_campaign(args["slug"])
            else seen
        ),
        about={
            "effect": "Others see an upcoming campaign without its name. "
            "Assistants no longer find it, and showing it again is done on "
            "the site."
        },
    )


def _campaign_words(row: dict) -> str:
    return said(
        {
            "name": row["name"],
            "kind": dict(CampaignKind.choices)[row["kind"]],
            "status": STATUS[row["status"]].lower(),
            "dates": _dates(row),
            "systems": ", ".join(s["name"] for s in row["systems"]),
            "tagline": row["tagline"],
        }
    )


SLUG_FORM = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _plan_create(user, args: dict) -> Plan:
    if not can_use_feature(user, "campaigns.manage"):
        # Whoever approves it becomes its maker, so a pilot who runs only
        # their own campaigns would be locked out of this one.
        raise SiteRefused(
            "You run only the campaigns you made yourself, so make this one "
            "on the site."
        )
    name = one_line(need(args, "name", "create"))
    for wanted in ("kind", "start", "end"):
        need(args, wanted, "create")
    if not SLUG_FORM.fullmatch(args["slug"]):
        raise misfit(
            "slug takes small letters, digits and single hyphens between "
            "them, such as spring-push."
        )
    # One answer for every slug that can't be used, hidden campaigns' too.
    if (
        args["slug"] in RESERVED_SLUGS
        or Campaign.objects.filter(slug=args["slug"]).exists()
    ):
        raise SiteRefused("That slug can't be used. Pick another one.")
    wanted_systems = listed(args.get("systems", ""))
    known = {
        system.name.casefold(): int(system.solar_system_id)
        for system in FeedMonitoredSystem.objects.all()
    }
    unknown = [s for s in wanted_systems if s.casefold() not in known]
    if unknown:
        raise SiteRefused(
            f"Not a warzone system the feed watches: {', '.join(unknown)}"
        )
    payload = CampaignCreateRequest(
        name=name,
        slug=args["slug"],
        kind=args["kind"],
        tagline=one_line(args.get("tagline", "")),
        start_at=_time(args, "start"),
        end_at=_time(args, "end"),
        system_ids=list(
            dict.fromkeys(known[s.casefold()] for s in wanted_systems)
        ),
    )
    made: list[dict] = []

    def save() -> None:
        site_calls.call(user, create_campaign, payload=payload)
        made[:] = [site_calls.call(user, get_settings, slug=args["slug"])]

    def now() -> str:
        return _campaign_words(made[0]) if made else "no such campaign"

    after = tried(save, now)
    made.clear()
    return Plan(
        target=f"A new campaign, {name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={"effect": "It starts as a draft that only managers see."},
        text=f"{name}\n{payload.tagline}",
    )


STATUS_ACTIONS = {
    "create": Action(
        ("Who decided to run this campaign?", "Are the times in EVE time?"),
        approver=SUPERUSERS,
    ),
    "hide": Action(
        ("Why should pilots stop seeing it?",), approver=SUPERUSERS
    ),
    **{
        name: Action(("Who decided this?",), approver=SUPERUSERS)
        for name in STATUS_MOVES
    },
}


def _plan_status(user, args: dict) -> Plan:
    if args["action"] == "create":
        return _plan_create(user, args)
    if args["action"] == "hide":
        return _plan_hide(user, args)
    return _plan_move(user, args)


# The tools ----------------------------------------------------------------


def _by_action(plans: dict) -> Callable[[object, dict], Plan]:
    def plan(user, args: dict) -> Plan:
        return plans[args["action"]](user, args, _settings(user, args))

    return plan


def _tool(name, description, properties, actions, plan, *needed, about=()):
    return ChangeTool(
        name,
        AgentArea.CAMPAIGNS,
        description,
        {
            "slug": SLUG,
            "action": choice_of("What to do.", actions),
            **properties,
        },
        ("slug", "action", *needed),
        "action",
        actions,
        plan,
        ("slug", "action", *about),
    )


START = text("Its start, like 2027-01-31 18:05, in EVE time.", 20)
END = text("Its end, like 2027-02-28 11:00, in EVE time.", 20)

CAMPAIGN_MANAGER_TOOLS = (
    _tool(
        "change_campaign_details",
        "Changes a campaign's name, its description, or its dates.",
        {
            "name": text("For rename: the new name.", 128),
            "tagline": text("For describe: the line under its name.", 200),
            "description": text(
                "For describe: all of its description, in Markdown. Empty "
                "clears it.",
                10_000,
            ),
            "start": START,
            "end": END,
        },
        DETAILS,
        _by_action(DETAIL_PLANS),
    ),
    _tool(
        "change_campaign_plan",
        "Changes what a campaign works on: its systems and their goals, the "
        "structures and timers in it, its ships, its posts and this week's "
        "targets. The settings and posts sections of get_campaign have the "
        "numbers it needs.",
        {
            "system": text(
                "For the system actions and add_structure: its name.", 100
            ),
            "goal": choice_of("What we want in the system.", GOALS),
            "role": choice_of("How the system counts in the plan.", ROLES),
            "priority": choice_of("How urgent the system is.", PRIORITIES),
            "warzone_objective": {
                "type": "boolean",
                "description": "For change_system: it is one of the systems "
                "the campaign fights over in Faction Warfare.",
            },
            "structure": text("For add_structure: its name.", 255),
            "structure_type": choice_of(
                "For add_structure: what it is.", STRUCTURE_TYPES
            ),
            "corporation": text("For add_structure: its owner.", 255),
            "alliance": text("For add_structure: the owner's alliance.", 255),
            "not_an_enemy": {
                "type": "boolean",
                "description": "For add_structure: the pilot confirmed it, "
                "although its owner isn't one of the campaign's enemies.",
            },
            "fitting": text("For add_structure: its scanned fit.", 10_000),
            "reinforce_hour": {
                "type": "integer",
                "description": "For add_structure: the hour it is "
                "reinforced to, in EVE time.",
                "minimum": 0,
                "maximum": 23,
            },
            "timer_id": whole_id("For add_timer: from list_timers."),
            "doctrine_id": whole_id("For add_doctrine: from list_doctrines."),
            "fitting_id": whole_id("For the fit actions: the fit."),
            "fit_role": text("For add_fit: its role, such as “Logi”.", 64),
            "post_id": whole_id(
                "For the post actions: from the posts section."
            ),
            "target_id": whole_id(
                "For set_target: from week_targets in the settings section."
            ),
            "target": {
                "type": "number",
                "description": "For set_target: the amount. Leave it out to "
                "accept the one that is proposed.",
                "minimum": 0,
                "maximum": 10_000_000,
            },
        },
        PLAN,
        _by_action(PLAN_PLANS),
        about=("system", "structure", "fitting_id", "post_id", "target_id"),
    ),
    _tool(
        "write_commander_order",
        "Writes the commander's order, the one line above a campaign's "
        "daily orders, as a draft. publish_commander_order shows it to "
        "pilots.",
        {"text": text("The whole order.", 280)},
        WRITE_ORDER,
        _plan_write_order,
        "text",
    ),
    _tool(
        "publish_commander_order",
        "Publishes the commander's order that is drafted now.",
        {},
        PUBLISH_ORDER,
        _plan_publish_order,
    ),
    _tool(
        "change_campaign_people",
        "Invites or removes a campaign's coordinators, and adds or removes "
        "the characters who hold its roles.",
        {
            "character": text("The character's exact name.", 255),
            "role": choice_of("For the role actions: which one.", ROLE_KINDS),
        },
        PEOPLE,
        _by_action(PEOPLE_PLANS),
        "character",
        about=("character", "role"),
    ),
    _tool(
        "change_campaign_status",
        "Makes a new campaign as a draft, puts one live, pauses, resumes or "
        "closes it, or hides it from everyone but its managers and "
        "coordinators.",
        {
            "slug": text(
                "The campaign's slug. For create: a new one, in small "
                "letters, digits and hyphens.",
                64,
            ),
            "name": text("For create: its name.", 128),
            "kind": choice_of("For create.", dict(CampaignKind.choices)),
            "tagline": text("For create: the line under its name.", 200),
            "start": START,
            "end": END,
            "systems": text(
                "For create: warzone systems by name, with commas. Faction "
                "Warfare needs at least one.",
                2000,
            ),
        },
        STATUS_ACTIONS,
        _plan_status,
    ),
)
