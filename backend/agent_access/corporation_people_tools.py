"""Who joins and leaves a corporation, for assistants (#3850, step 4).

Each saves with the website's own endpoint, for whoever may do it there.
Nothing here accepts an applicant, decides that a pilot can't rejoin, or
kicks anyone: people do that.
"""

from __future__ import annotations

from functools import partial

from alliance.helpers.access import can_promote_pilot
from alliance.helpers.status_change import (
    ALUMNI_REASON_MAX,
    can_change_status,
    current_status,
    restore_status,
    transition_error,
)
from applications.l3arn import validate_application_description
from applications.models import (
    EveCorporationApplication,
    open_application_detail,
    open_application_for_user,
)
from applications.requirements.services import apply_blockers
from applications.router import (
    CorporationApplicationRequest,
    RejectCorporationApplicationRequest,
    TransferCorporationApplicationRequest,
    create_corporation_application,
    reject_corporation_application,
    transfer_corporation_application,
)
from applications.viewer import takes_applications
from dual_citizens.endpoints.delete_member import delete_member
from dual_citizens.endpoints.post_member import post_member
from dual_citizens.helpers import active_flag, known_character
from dual_citizens.leaders import (
    FlagDualCitizenRequest,
    may_change,
    state,
)
from dual_citizens.models import DualCitizenFlag
from eveonline.endpoints.corporations.post_corp_member_promote import (
    post_corp_member_promote,
)
from eveonline.endpoints.corporations.post_corp_member_status import (
    CorporationMemberStatusRequest,
    post_corp_member_status,
)
from eveonline.helpers.alliances import member_corporations
from eveonline.helpers.characters import user_primary_character
from eveonline.helpers.characters.identity import owned_by_q
from eveonline.helpers.corporations.applications import (
    can_review_corporation_applications,
    user_holds_application_review_permission,
)
from eveonline.helpers.corporations.permissions import (
    can_manage_corporation,
    can_promote_corporation_trials,
    can_view_member_characters,
    led_member_corporations,
    promotes_alliance_wide,
    user_is_tracked_ceo,
)
from eveonline.models import EveCharacter, EveCorporation
from exits.endpoints.get_departures import get_departures
from exits.endpoints.post_departure_answers import post_departure_answers
from exits.endpoints.schemas import DepartureAnswerRequest
from exits.helpers.listing import STATE_ALL
from exits.models import (
    REASON_KICKED_INACTIVE,
    REASON_KICKED_OTHER,
    REASON_LEFT,
)
from groups.models import UserCommunityStatus
from manage_hub.assistant_requests import THE_PILOT, corporation_leaders
from recruitment.models import ScoutOutreach
from recruitment.router import post_scout_outreach
from recruitment.schemas import ScoutOutreachRequest
from recruitment.scout_links import tracked_base_url

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .rules import PLAN_SAYS, RIGHT_AWAY, Action, ChangeTool, Plan, one_match

CORPORATION_ID = whole_id("The corporation, from get_corporation.")
MAX_APPLICATION = 4000


def named_corporation(args: dict) -> EveCorporation:
    corporation = (
        EveCorporation.objects.select_related("ceo", "alliance")
        .filter(corporation_id=args["corporation_id"])
        .first()
    )
    if corporation is None:
        raise misfit("There is no corporation with that corporation_id.")
    return corporation


# Who is offered which tool: each plan checks the corporation named.


def reviews_applicants(user) -> bool:
    return (
        user_holds_application_review_permission(user)
        or led_member_corporations(user).exists()
        or member_corporations()
        .filter(owned_by_q(user.pk, "recruiters__"))
        .exists()
    )


def ends_trials(user) -> bool:
    return (
        promotes_alliance_wide(user) or led_member_corporations(user).exists()
    )


def answers_departures(user) -> bool:
    return user.is_superuser or any(
        user_is_tracked_ceo(user, corporation)
        for corporation in EveCorporation.objects.filter(
            owned_by_q(user.pk, "ceo__")
        ).select_related("alliance", "ceo")
    )


def _main_name(user) -> str:
    main = user_primary_character(user)
    return main.character_name if main else user.username


# apply_to_corporation ----------------------------------------------------

APPLY = {
    "apply": Action(
        (
            "Are these the pilot's own words, and did they read them?",
            "Did the pilot choose this corporation, and see what it asks for "
            "(get_corporation, sections requirements and my_match)?",
        ),
        approver=THE_PILOT,
    )
}


def _plan_apply(user, args: dict) -> Plan:
    corporation = named_corporation(args)
    words = args["application"].strip()
    if not takes_applications(corporation):
        raise misfit(f"{corporation.name} is not taking applications.")
    if user_primary_character(user) is None:
        raise misfit("The pilot needs to set a main character first.")
    if not words:
        raise misfit("application is empty.")
    problem = validate_application_description(words)
    if problem:
        raise misfit(problem)
    waiting = open_application_for_user(user)
    if waiting:
        raise misfit(open_application_detail(waiting))
    unmet = [check.text for check in apply_blockers(corporation, user.pk)]
    anyway = args.get("apply_anyway", False)
    if unmet and not anyway:
        raise misfit(
            f"The pilot doesn't meet {corporation.name}'s requirements yet: "
            f"{'; '.join(unmet)}. If they want to apply all the same, "
            "apply_anyway is true and the recruiter is told."
        )
    dual_citizen = args.get("dual_citizen", False)
    after = f"applied, saying: {words}"
    if dual_citizen:
        after += (
            "\nSaid yes to: are you a dual citizen? Discord asks them for "
            "the character they fly in their other group."
        )
    if unmet:
        after += f"\nThe recruiter sees what isn't met: {'; '.join(unmet)}."
    return Plan(
        target=f"{_main_name(user)}'s application to {corporation.name}",
        before="no open application",
        after=after,
        save=lambda: site_calls.call(
            user,
            create_corporation_application,
            corporation_id=corporation.corporation_id,
            payload=CorporationApplicationRequest(
                description=words,
                override_requirements=anyway,
                dual_citizen=dual_citizen,
            ),
        ),
        now=lambda: "no open application",
        text=words,
    )


# decline_corporation_application -----------------------------------------

DECLINE = {
    "decline": Action(
        (
            "Did the recruiter decide to decline this pilot?",
            "Is this the reason they gave? Only reviewers see it.",
        ),
        RIGHT_AWAY,
    ),
    "pass_on": Action(
        (
            "Did the recruiter choose the corporation it goes to?",
            "Does the applicant know their application moves?",
        ),
        RIGHT_AWAY,
    ),
}
_REASONS = dict(EveCorporationApplication.REJECTION_REASON_CHOICES)


def _plan_decline(user, args: dict) -> Plan:
    corporation = named_corporation(args)
    if not can_review_corporation_applications(
        user, corporation.corporation_id
    ):
        raise misfit("The pilot doesn't review that corporation's applicants.")
    waiting = EveCorporationApplication.objects.filter(
        corporation_id=corporation.corporation_id, status="pending"
    ).select_related("user__eveplayer__primary_character")
    application = one_match(
        "applicant",
        args["pilot"],
        {str(row.pk): (_main_name(row.user), row) for row in waiting},
    )
    ids = {
        "corporation_id": corporation.corporation_id,
        "application_id": application.pk,
    }
    note = args.get("note", "").strip()
    if args["action"] == "pass_on":
        after, save = _pass_on(user, args, ids)
        note = ""
    else:
        reason = need(args, "decline_reason", "decline")
        after = f"rejected: {_REASONS[reason]}"
        if note:
            after += f". Note for reviewers: {note}"

        def save():
            return site_calls.call(
                user,
                reject_corporation_application,
                payload=RejectCorporationApplicationRequest(
                    reason=reason, note=note
                ),
                **ids,
            )

    def now() -> str:
        row = EveCorporationApplication.objects.get(pk=application.pk)
        where = EveCorporation.objects.get(corporation_id=row.corporation_id)
        return f"{row.status}, at {where.name}"

    return Plan(
        target=f"{_main_name(application.user)}'s application to "
        f"{corporation.name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        text=note,
        old=ids,
    )


def _pass_on(user, args: dict, ids: dict):
    wanted = need(args, "to_corporation", "pass_on")
    to = one_match(
        "corporation taking applications",
        wanted,
        {
            str(row.corporation_id): (row.name, row)
            for row in EveCorporation.objects.select_related("alliance")
            if takes_applications(row)
            and row.corporation_id != ids["corporation_id"]
        },
    )
    return f"pending, at {to.name}", lambda: site_calls.call(
        user,
        transfer_corporation_application,
        payload=TransferCorporationApplicationRequest(
            corporation_id=to.corporation_id
        ),
        **ids,
    )


# Members -----------------------------------------------------------------

PROMOTE = {
    "end_trial": Action(
        (
            "Did the pilot you help name this member?",
            "Does corp_trial_tasks or their own word say the trial is done?",
        ),
        RIGHT_AWAY,
    )
}
LEAVE = {
    "on_leave": Action(
        ("Did the CEO name this member, and say they are away?",), RIGHT_AWAY
    ),
    "back": Action(("Did this member come back?",), RIGHT_AWAY),
}
ALUMNI = {
    "make_alumni": Action(
        (
            "Did the pilot you help name this member?",
            "Did they agree to the write-up? The member gets it on Discord.",
        ),
        approver=PLAN_SAYS,
    )
}
_STATUS_WORDS = {
    UserCommunityStatus.STATUS_ACTIVE: "active",
    UserCommunityStatus.STATUS_TRIAL: "on trial",
    UserCommunityStatus.STATUS_ON_LEAVE: "on leave",
    UserCommunityStatus.STATUS_ALUMNI: "alumni",
}


def _status_words(user) -> str:
    return _STATUS_WORDS.get(current_status(user), "active")


def _corporation_member(user, args: dict, allowed=can_manage_corporation):
    """(corporation, the member named), for people who may change members."""
    corporation = named_corporation(args)
    if not allowed(user, corporation):
        raise misfit("The pilot doesn't manage that corporation's members.")
    rows = EveCharacter.objects.filter(
        corporation_id=corporation.corporation_id, user__isnull=False
    ).select_related("user")
    member = one_match(
        "member",
        args["member"],
        {str(c.character_id): (c.character_name, c) for c in rows},
    )
    return corporation, member


def _member_plan(corporation, member, after, save, **more) -> Plan:
    return Plan(
        target=f"{member.character_name} of {corporation.name}",
        before=_status_words(member.user),
        after=after,
        save=save,
        now=lambda: _status_words(member.user),
        old={"status": current_status(member.user), "user_id": member.user_id},
        **more,
    )


def _plan_promote(user, args: dict) -> Plan:
    corporation, member = _corporation_member(
        user, args, can_promote_corporation_trials
    )
    if current_status(member.user) != UserCommunityStatus.STATUS_TRIAL:
        raise misfit(f"{member.character_name} isn't on trial.")
    if not can_promote_pilot(user, member.user):
        raise misfit(
            f"The pilot can't end {member.character_name}'s trial: that's for "
            "the leaders of the corporation their main is in, or an executor."
        )
    return _member_plan(
        corporation,
        member,
        "active",
        lambda: site_calls.call(
            user,
            post_corp_member_promote,
            corporation_id=corporation.corporation_id,
            character_id=member.character_id,
        ),
    )


def _plan_status(user, args: dict) -> Plan:
    corporation, member = _corporation_member(user, args)
    action = {"on_leave": "leave", "back": "restore"}[args["action"]]
    status = current_status(member.user)
    if action == "restore" and status != UserCommunityStatus.STATUS_ON_LEAVE:
        # The site also brings alumni back: that one stays there.
        raise misfit(f"{member.character_name} isn't on leave.")
    if not can_change_status(user, member.user, action, status):
        raise misfit(
            "On the site, only the CEO of the member's own corporation puts "
            "them on leave."
            if action == "leave"
            else "The site doesn't let the pilot change this member."
        )
    problem = transition_error(action, status)
    if problem:
        raise misfit(f"{member.character_name}: {problem}.")
    after = (
        "on leave"
        if action == "leave"
        else _STATUS_WORDS[restore_status(member.user, status)]
    )
    return _member_plan(
        corporation,
        member,
        after,
        _save_status(user, corporation, member, action),
    )


def _save_status(user, corporation, member, action: str, reason: str = ""):
    return lambda: site_calls.call(
        user,
        post_corp_member_status,
        corporation_id=corporation.corporation_id,
        character_id=member.character_id,
        payload=CorporationMemberStatusRequest(action=action, reason=reason),
    )


def _plan_alumni(user, args: dict) -> Plan:
    corporation, member = _corporation_member(user, args)
    words = args["write_up"].strip()
    if not words:
        raise misfit("write_up is empty: the member gets it on Discord.")
    problem = transition_error("alumni", current_status(member.user))
    if problem:
        raise misfit(f"{member.character_name}: {problem}.")
    # A director may ask. On the site only the CEO does it, so a director's
    # approval is refused there when it is saved.
    return _member_plan(
        corporation,
        member,
        f"alumni, told: {words}",
        _save_status(user, corporation, member, "alumni", words),
        text=words,
        approver=corporation_leaders(corporation.corporation_id),
    )


# flag_dual_citizen -------------------------------------------------------

DUAL_CITIZEN = {
    "flag": Action(
        (
            "Did the pilot you help see who this is and why, and say yes to "
            "this member?",
            "Does how_they_know say why? Only leaders and recruiters read "
            "it.",
        ),
        RIGHT_AWAY,
    ),
    "remove": Action(
        ("Did the pilot you help say this member isn't a dual citizen?",),
        RIGHT_AWAY,
    ),
}


_FLAGGED = "flagged as a dual citizen, "
_LINKED = "character linked"
_NOT_LINKED = "no character linked yet"


def _flag_words(user) -> str:
    """Without the reason or the character: not everyone may read those."""
    flag = active_flag(user)
    if flag is None:
        return "not flagged"
    return _FLAGGED + (_LINKED if flag.linked_character else _NOT_LINKED)


def _flag_details(viewer, corporation, pilot) -> dict:
    """The reason and the character, for who reads them on the site."""
    flag = state(
        viewer,
        pilot,
        reveal_characters=can_view_member_characters(viewer, corporation),
    ).flag
    if flag is None:
        return {}
    details = {}
    if flag.reason:
        details["reason_now"] = {site_calls.WRITTEN: flag.reason}
    if flag.character:
        details["linked_character"] = flag.character.character_name
    return details


def _told_when_flagged(viewer, corporation, known) -> str:
    if known is None:
        return (
            "Discord asks the member for the character they fly in their "
            "other group."
        )
    name = (
        known.character_name
        if can_view_member_characters(viewer, corporation)
        else "their character in another alliance"
    )
    return f"We link {name}, and Discord tells the member."


def _plan_dual_citizen(user, args: dict) -> Plan:
    corporation, member = _corporation_member(user, args)
    name = member.character_name
    if not may_change(user, member.user):
        raise misfit("Another leader decides about the pilot's own flag.")
    flagged = active_flag(member.user) is not None
    ids = {
        "corporation_id": corporation.corporation_id,
        "character_id": member.character_id,
    }
    how = args.get("how_they_know", "").strip()
    if args["action"] == "remove":
        if not flagged:
            raise misfit(f"{name} isn't flagged as a dual citizen.")
        after, told = "not flagged", "Nobody is told."
        save = partial(site_calls.call, user, delete_member, **ids)
    else:
        if flagged:
            raise misfit(f"{name} is already flagged as a dual citizen.")
        if not how:
            raise misfit("how_they_know is empty: how does the pilot know?")
        known = known_character(member.user)
        after = _FLAGGED + (_LINKED if known else _NOT_LINKED)
        told = _told_when_flagged(user, corporation, known)
        save = partial(
            site_calls.call,
            user,
            post_member,
            **ids,
            payload=FlagDualCitizenRequest(reason=how),
        )
    return Plan(
        target=f"{name} of {corporation.name}",
        before=_flag_words(member.user),
        after=after,
        save=save,
        now=lambda: _flag_words(member.user),
        about={
            "message": told,
            **({"how_they_know": how} if how else {}),
            **_flag_details(user, corporation, member.user),
        },
        text=how,
    )


# answer_departures -------------------------------------------------------

_LEFT = {
    REASON_LEFT: "left on their own",
    REASON_KICKED_INACTIVE: "kicked for being inactive",
    REASON_KICKED_OTHER: "kicked for another reason",
}
_LEFT_QUESTIONS = (
    "Did the CEO say this is why the pilot left?",
    "May the pilot come back? If not, the CEO says so on the site.",
)
DEPARTURE = {name: Action(_LEFT_QUESTIONS, RIGHT_AWAY) for name in _LEFT}


def _plan_departure(user, args: dict) -> Plan:
    corporation = named_corporation(args)

    def rows() -> list[dict]:
        return site_calls.call(
            user,
            get_departures,
            corporation_id=corporation.corporation_id,
            state=STATE_ALL,
        )

    listed = rows()
    options = {
        str(row["character_id"]): (
            row["character_name"] or f"Character {row['character_id']}",
            row,
        )
        for row in listed
        if not row["reason"]
    }
    options.update(
        {
            str(row["character_id"]): (row["character_name"], row)
            for row in listed
            if row["reason"] and str(row["character_id"]) not in options
        }
    )
    row = one_match("pilot who left", args["pilot"], options)
    if row["can_rejoin"] is False or row["flag_id"]:
        raise misfit(
            f"{row['character_name']} is marked as not allowed to rejoin. "
            "Only a person changes that, on the site."
        )
    why = args["why"]
    # A note that is there already stays, unless this call replaces it.
    note = args.get("note", row["note"] or "").strip()

    def words(found: dict | None) -> str:
        reason = found["reason"] if found else ""
        return _LEFT.get(reason, "not answered")

    def now() -> str:
        return words(
            next(
                (
                    r
                    for r in rows()
                    if r["departure_ids"] == row["departure_ids"]
                ),
                None,
            )
        )

    after = _LEFT[why]
    return Plan(
        target=f"Why {row['character_name']} left {corporation.name}",
        before=words(row),
        after=after,
        save=lambda: site_calls.call(
            user,
            post_departure_answers,
            corporation_id=corporation.corporation_id,
            payload=DepartureAnswerRequest(
                departure_ids=row["departure_ids"],
                reason=why,
                can_rejoin=None if why == REASON_LEFT else True,
                note=note,
            ),
        ),
        now=now,
        about={
            **({"alts_too": row["alt_names"]} if row["alt_names"] else {}),
            **({"note": note} if note else {}),
        },
        text=note,
        old={"reason": row["reason"], "note": row["note"]},
    )


# track_scout_reply -------------------------------------------------------

SCOUT = {
    "track": Action(
        ("Is this the thread the recruiter is replying to?",), RIGHT_AWAY
    )
}


def _plan_scout(user, args: dict) -> Plan:
    url = args["thread_url"].strip()[:500]

    def now() -> str:
        found = ScoutOutreach.objects.filter(thread_url=url).first()
        if found is None:
            return "not tracked"
        return f"tracked: links start with {tracked_base_url(found.code)}"

    if now() != "not tracked":
        raise misfit(f"This thread is already {now()}.")
    return Plan(
        target=f"Reply to {url}"[:200],
        before="not tracked",
        after="tracked, with a link of its own",
        save=lambda: site_calls.call(
            user,
            post_scout_outreach,
            payload=ScoutOutreachRequest(
                surface=args["place"],
                thread_url=url,
                prospect=args.get("pilot", ""),
                seat=args.get("seat", ""),
            ),
        ),
        now=now,
    )


_MEMBER = text("The member's character name.", 100)

PEOPLE_TOOLS = (
    ChangeTool(
        "apply_to_corporation",
        AgentArea.CORPORATIONS,
        "Apply to one of our corporations, in the pilot's own words.",
        {
            "corporation_id": CORPORATION_ID,
            "action": choice_of("What to do.", APPLY),
            "application": text(
                "The application: what the pilot wrote or said about "
                "themselves.",
                MAX_APPLICATION,
            ),
            "apply_anyway": {
                "type": "boolean",
                "description": "Apply without meeting a requirement. Only "
                "when the pilot says so.",
            },
            "dual_citizen": {
                "type": "boolean",
                "description": "The application asks: are you a dual "
                "citizen, with characters in other alliances or "
                "corporations? True when the pilot says yes.",
            },
        },
        ("corporation_id", "action", "application"),
        "action",
        APPLY,
        _plan_apply,
        ("corporation_id",),
    ),
    ChangeTool(
        "decline_corporation_application",
        AgentArea.CORPORATIONS,
        "For recruiters, directors and CEOs: decline one applicant, or pass "
        "the application to another of our corporations. Accepting is done "
        "on the site.",
        {
            "corporation_id": CORPORATION_ID,
            "pilot": text("The applicant's main character.", 100),
            "action": choice_of("What to do.", DECLINE),
            "decline_reason": choice_of("For decline: why.", _REASONS),
            "note": text(
                "For decline: a note only reviewers see.",
                EveCorporationApplication.REJECTION_NOTE_MAX_LENGTH,
            ),
            "to_corporation": text(
                "For pass_on: the corporation it goes to.", 100
            ),
        },
        ("corporation_id", "pilot", "action"),
        "action",
        DECLINE,
        _plan_decline,
        ("corporation_id", "pilot", "action"),
    ),
    ChangeTool(
        "promote_trial_member",
        AgentArea.CORPORATIONS,
        "For CEOs, directors and alliance executors: end one member's trial.",
        {
            "corporation_id": CORPORATION_ID,
            "member": _MEMBER,
            "action": choice_of("What to do.", PROMOTE),
        },
        ("corporation_id", "member", "action"),
        "action",
        PROMOTE,
        _plan_promote,
        ("corporation_id", "member"),
    ),
    ChangeTool(
        "change_pilot_leave",
        AgentArea.CORPORATIONS,
        "Put one member on leave (their CEO), or bring them back (their CEO "
        "and directors).",
        {
            "corporation_id": CORPORATION_ID,
            "member": _MEMBER,
            "action": choice_of("What to do.", LEAVE),
        },
        ("corporation_id", "member", "action"),
        "action",
        LEAVE,
        _plan_status,
        ("corporation_id", "member", "action"),
    ),
    ChangeTool(
        "make_alumni",
        AgentArea.CORPORATIONS,
        "For CEOs and directors: ask to move one member to alumni. The CEO "
        "approves it on the site.",
        {
            "corporation_id": CORPORATION_ID,
            "member": _MEMBER,
            "action": choice_of("What to do.", ALUMNI),
            "write_up": text(
                "Why, in words the member gets on Discord.", ALUMNI_REASON_MAX
            ),
        },
        ("corporation_id", "member", "action", "write_up"),
        "action",
        ALUMNI,
        _plan_alumni,
        ("corporation_id", "member"),
    ),
    ChangeTool(
        "flag_dual_citizen",
        AgentArea.CORPORATIONS,
        "For CEOs and directors: flag one member as a dual citizen, who also "
        "flies in another alliance or corporation, or remove the flag. We "
        "link that character if we know it, or ask them for it. "
        "corp_likely_dual_citizens finds them.",
        {
            "corporation_id": CORPORATION_ID,
            "member": _MEMBER,
            "action": choice_of("What to do.", DUAL_CITIZEN),
            "how_they_know": text(
                "For flag: how the pilot knows. Leaders and recruiters read "
                "it, the member doesn't.",
                DualCitizenFlag.REASON_MAX_LENGTH,
            ),
        },
        ("corporation_id", "member", "action"),
        "action",
        DUAL_CITIZEN,
        _plan_dual_citizen,
        ("corporation_id", "member"),
    ),
    ChangeTool(
        "answer_departures",
        AgentArea.CORPORATIONS,
        "For a CEO: say why one pilot left the corporation. A pilot who may "
        "not rejoin is marked on the site.",
        {
            "corporation_id": CORPORATION_ID,
            "pilot": text("The pilot who left.", 100),
            "why": choice_of("Why they left.", DEPARTURE),
            "note": text("A note for the alliance's CEOs.", 1000),
        },
        ("corporation_id", "pilot", "why"),
        "why",
        DEPARTURE,
        _plan_departure,
        ("corporation_id", "pilot"),
    ),
    ChangeTool(
        "track_scout_reply",
        AgentArea.CORPORATIONS,
        "For the recruitment scout: a tracked link for a reply to a pilot "
        "looking for a corporation. Posts nothing.",
        {
            "action": choice_of("What to do.", SCOUT),
            "place": choice_of(
                "Where the thread is: r/evejobs, r/Eve or the EVE forums.",
                ("evejobs", "eve", "forums"),
            ),
            "thread_url": text("The thread's address.", 500),
            "pilot": text("Who is looking.", 100),
            "seat": text("What they look for, such as logi or FC.", 64),
        },
        ("action", "place", "thread_url"),
        "action",
        SCOUT,
        _plan_scout,
        ("thread_url",),
    ),
)
