"""Who is in a tribe group, for assistants (#3850, step 4): applying,
answering an application, inviting, leaving, ranks and chiefs.

Each saves with the website's own endpoint, for whoever may do it there.
What needs approval waits on the approval page (one_offs.py).
"""

from __future__ import annotations

from eveonline.helpers.characters import (
    user_characters,
    user_primary_character,
)
from manage_hub.assistant_actions import SUPERUSERS
from manage_hub.assistant_requests import THE_PILOT, group_chiefs
from tribes.endpoints.chief_assign.get_candidates import get_chief_candidates
from tribes.endpoints.chief_assign.put_chief import (
    put_group_chief,
    put_tribe_chief,
)
from tribes.endpoints.chief_assign.schemas import SetChiefRequest
from tribes.endpoints.chief_volunteers.schemas import VolunteerRequest
from tribes.endpoints.chief_volunteers.seat_volunteers import (
    post_chief_volunteer,
)
from tribes.endpoints.configuration.post_group_step_down import (
    post_group_step_down,
)
from tribes.endpoints.configuration.post_tribe_step_down import (
    post_tribe_step_down,
)
from tribes.endpoints.configuration.schemas import StepDownIn
from tribes.endpoints.invitations.get_invitation_candidates import (
    get_invitation_candidates,
)
from tribes.endpoints.invitations.post_group_invitations import (
    post_group_invitations,
)
from tribes.endpoints.invitations.post_invitation_accept import (
    post_invitation_accept,
)
from tribes.endpoints.invitations.post_invitation_decline import (
    post_invitation_decline,
)
from tribes.endpoints.invitations.schemas import (
    AcceptInvitationRequest,
    SendInvitationsRequest,
)
from tribes.endpoints.memberships.delete_membership import delete_membership
from tribes.endpoints.memberships.delete_membership_character import (
    delete_membership_character,
)
from tribes.endpoints.memberships.post_membership import post_membership
from tribes.endpoints.memberships.post_membership_approve import (
    post_membership_approve,
)
from tribes.endpoints.memberships.post_membership_character import (
    post_membership_character,
)
from tribes.endpoints.memberships.post_membership_deny import (
    post_membership_deny,
)
from tribes.endpoints.memberships.schemas import (
    AddCharacterRequest,
    ApplyToGroupRequest,
)
from tribes.endpoints.ranks.patch_membership_rank import patch_membership_rank
from tribes.endpoints.ranks.post_group_rank import post_group_rank
from tribes.endpoints.ranks.schemas import MembershipRankIn, RankIn
from tribes.helpers import user_can_manage_group
from tribes.helpers.chiefs import (
    group_chief_ids,
    has_pending_offer,
    may_volunteer,
    seat_is_open,
)
from tribes.helpers.invitations import MAX_INVITES_PER_SEND, open_invitation
from tribes.helpers.membership_decisions import (
    COOLDOWN_DAYS,
    DECISION_REASONS,
    MESSAGE_MAX,
)
from tribes.helpers.structure import can_manage_structure
from tribes.models import (
    Tribe,
    TribeChiefVolunteer,
    TribeGroup,
    TribeGroupInvitation,
    TribeGroupMembership,
)

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .rules import PLAN_SAYS, RIGHT_AWAY, Action, ChangeTool, Plan, one_match

GROUP_ID = whole_id("The group, from get_tribe, section groups.")
NOT_MEMBER = "not in the group"


# Finding things ----------------------------------------------------------


def active_group(args: dict) -> TribeGroup:
    group = (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=args["group_id"], is_active=True, tribe__is_active=True)
        .first()
    )
    if group is None:
        raise misfit("There is no active tribe group with that group_id.")
    return group


def led_group(user, args: dict) -> TribeGroup:
    """The group, if this pilot is one of the people who manage it."""
    group = (
        TribeGroup.objects.select_related("tribe")
        .filter(pk=args["group_id"])
        .first()
    )
    if group is None or not user_can_manage_group(user, group):
        raise misfit("This pilot leads no tribe group with that group_id.")
    return group


def where(group: TribeGroup) -> str:
    return f"{group.tribe.name} / {group.name}"


def pilot_name(user) -> str:
    if user is None:
        return "nobody"
    main = user_primary_character(user)
    return main.character_name if main else user.username


def names_in(value: str) -> list[str]:
    """The parts of a comma-separated list, each once."""
    parts = (" ".join(part.split()) for part in value.split(","))
    return list(dict.fromkeys(part for part in parts if part))


def _my_characters(user, args: dict, verb: str) -> list:
    options = {
        str(c.character_id): (c.character_name, c)
        for c in user_characters(user)
    }
    names = names_in(need(args, "characters", verb))
    if not names:
        raise misfit(f"{verb} needs characters.")
    picked = {
        found.character_id: found
        for found in (one_match("character", n, options) for n in names)
    }
    return list(picked.values())


def _membership(user, group: TribeGroup) -> TribeGroupMembership | None:
    return TribeGroupMembership.objects.filter(
        user=user, tribe_group=group
    ).first()


_STATUS = {
    TribeGroupMembership.STATUS_PENDING: "applied",
    TribeGroupMembership.STATUS_ACTIVE: "member",
}


def _standing(user, group: TribeGroup) -> str:
    """Where a pilot stands with the group, in words."""
    membership = _membership(user, group)
    status = _STATUS.get(membership.status) if membership else None
    if status is None:
        invited = open_invitation(user, group)
        return f"{NOT_MEMBER}, invited" if invited else NOT_MEMBER
    names = sorted(
        membership.characters.values_list(
            "character__character_name", flat=True
        )
    )
    return f"{status} with {', '.join(names) or 'no characters'}"


def _member(group: TribeGroup, status: str, wanted: str, kind: str):
    rows = TribeGroupMembership.objects.filter(
        tribe_group=group, status=status
    ).select_related("user__eveplayer__primary_character", "rank")
    return one_match(
        kind, wanted, {str(m.pk): (pilot_name(m.user), m) for m in rows}
    )


# apply_to_tribe ----------------------------------------------------------

APPLY = {
    "apply": Action(
        (
            "Did the pilot pick this group and these characters?",
            "Did the pilot see what the group asks for (get_tribe, section "
            "requirements)?",
        ),
        RIGHT_AWAY,
    ),
    "accept_invite": Action(
        ("Did the pilot say yes to this invite, with these characters?",),
        RIGHT_AWAY,
    ),
    "decline_invite": Action(
        ("Did the pilot say no to this invite?",), RIGHT_AWAY
    ),
    "add_character": Action(
        ("Did the pilot pick this character for the group?",), RIGHT_AWAY
    ),
    "remove_character": Action(
        ("Did the pilot ask to take this character out of the group?",),
        RIGHT_AWAY,
    ),
}


def _plan_apply(user, args: dict) -> Plan:
    group, verb = active_group(args), args["action"]
    ids = {"tribe_id": group.tribe_id, "group_id": group.pk}
    if verb == "apply":
        picked = _my_characters(user, args, verb)
        after = f"applied with {_names(picked)}"
        payload = ApplyToGroupRequest(
            character_ids=[c.character_id for c in picked]
        )

        def save():
            return site_calls.call(
                user, post_membership, payload=payload, **ids
            )

    elif verb in ("accept_invite", "decline_invite"):
        after, save = _answer_invite(user, args, group, verb)
    else:
        after, save = _one_character(user, args, group, verb)
    return Plan(
        target=f"{pilot_name(user)} in {where(group)}",
        before=_standing(user, group),
        after=after,
        save=save,
        now=lambda: _standing(user, group),
    )


def _names(characters) -> str:
    return ", ".join(sorted(c.character_name for c in characters))


def _answer_invite(user, args: dict, group: TribeGroup, verb: str):
    invitation = open_invitation(user, group)
    if invitation is None:
        raise misfit(f"There is no open invite to {where(group)}.")
    if verb == "decline_invite":
        return NOT_MEMBER, lambda: site_calls.call(
            user, post_invitation_decline, invitation_id=invitation.pk
        )
    picked = _my_characters(user, args, verb)
    return f"member with {_names(picked)}", lambda: site_calls.call(
        user,
        post_invitation_accept,
        invitation_id=invitation.pk,
        payload=AcceptInvitationRequest(
            character_ids=[c.character_id for c in picked]
        ),
    )


def _one_character(user, args: dict, group: TribeGroup, verb: str):
    membership = _membership(user, group)
    if membership is None or membership.status not in _STATUS:
        raise misfit(f"The pilot isn't in {where(group)} and hasn't applied.")
    committed = {
        str(row.character.character_id): (
            row.character.character_name,
            row.character,
        )
        for row in membership.characters.select_related("character")
    }
    ids = {
        "tribe_id": group.tribe_id,
        "group_id": group.pk,
        "membership_id": membership.pk,
    }
    now = [character for _, character in committed.values()]
    status = _STATUS[membership.status]
    if verb == "add_character":
        picked = _my_characters(user, args, verb)
        if len(picked) != 1:
            raise misfit("add_character takes one character at a time.")
        added = picked[0]
        left = {c.character_id: c for c in [*now, added]}.values()
        return f"{status} with {_names(left)}", lambda: site_calls.call(
            user,
            post_membership_character,
            payload=AddCharacterRequest(character_id=added.character_id),
            **ids,
        )
    gone = one_match("character", need(args, "characters", verb), committed)
    left = [c for c in now if c.character_id != gone.character_id]
    return (
        f"{status} with {_names(left) or 'no characters'}",
        lambda: site_calls.call(
            user,
            delete_membership_character,
            character_id=gone.character_id,
            **ids,
        ),
    )


# volunteer_as_chief ------------------------------------------------------

VOLUNTEER = {
    "volunteer": Action(
        (
            "Did the pilot ask to lead this, and agree to the note?",
            "Does the pilot know their offer goes to the executor?",
        ),
        approver=THE_PILOT,
    ),
    "step_down": Action(
        ("Did the pilot say they want to stop leading this?",),
        approver=THE_PILOT,
    ),
}


def _seat(args: dict) -> tuple[Tribe, TribeGroup | None]:
    """The seat: a group's, or the whole tribe's without a group_id."""
    tribe = Tribe.objects.filter(pk=args["tribe_id"], is_active=True).first()
    if tribe is None:
        raise misfit("There is no active tribe with that tribe_id.")
    if not args.get("group_id"):
        return tribe, None
    group = active_group(args)
    if group.tribe_id != tribe.pk:
        raise misfit(f"That group isn't part of {tribe.name}.")
    return tribe, group


def _leads(user, tribe: Tribe, group: TribeGroup | None) -> bool:
    if group is None:
        return tribe.chief_id == user.pk
    return user.pk in group_chief_ids(group)


def _seat_words(user, tribe: Tribe, group: TribeGroup | None) -> str:
    if _leads(user, tribe, group):
        return "chief"
    if has_pending_offer(user, tribe, group):
        return "has offered to lead"
    return "not a chief"


def _plan_volunteer(user, args: dict) -> Plan:
    tribe, group = _seat(args)
    name = where(group) if group else tribe.name
    note = " ".join(args.get("note", "").split())
    before = _seat_words(user, tribe, group)
    if args["action"] == "volunteer":
        after = "has offered to lead" + (f", saying: {note}" if note else "")
        if before != "not a chief":
            after = before
        elif not seat_is_open(tribe, group):
            raise misfit(f"{name} isn't looking for a chief.")
        elif not may_volunteer(user, tribe, group):
            raise misfit(
                f"The pilot can't volunteer for {name} yet: a chief comes "
                "from the group's members, after some time in it."
                if group
                else f"The site doesn't let the pilot lead {name}."
            )

        def save():
            return site_calls.call(
                user,
                post_chief_volunteer,
                tribe_id=tribe.pk,
                payload=VolunteerRequest(
                    tribe_group_id=group.pk if group else None, note=note
                ),
            )

    else:
        if before != "chief":
            raise misfit(f"The pilot isn't a chief of {name}.")
        after, note = "not a chief", ""

        def save():
            if group is None:
                return site_calls.call(
                    user,
                    post_tribe_step_down,
                    tribe_id=tribe.pk,
                    payload=StepDownIn(),
                )
            return site_calls.call(
                user,
                post_group_step_down,
                tribe_id=tribe.pk,
                group_id=group.pk,
                payload=StepDownIn(),
            )

    return Plan(
        target=f"{pilot_name(user)} as a chief of {name}",
        before=before,
        after=after,
        save=save,
        now=lambda: _seat_words(user, tribe, group),
        text=note,
    )


# decide_tribe_application ------------------------------------------------

DECIDE = {
    "accept": Action(
        (
            "Did the chief decide to accept this pilot?",
            "Does each character meet the requirements (list_group_applicants,"
            " section review), or did the chief choose to accept anyway?",
        ),
        RIGHT_AWAY,
    ),
    "decline": Action(
        (
            "Did the chief decide to decline this pilot?",
            "Did the chief agree to the reason, the wait and the message the "
            "pilot gets?",
        ),
        RIGHT_AWAY,
    ),
}


def _decision_message(args: dict) -> str:
    message = args.get("message", "").strip()
    if len(message) > MESSAGE_MAX:
        raise misfit(f"Keep the message under {MESSAGE_MAX} characters.")
    return message


def _plan_decision(user, args: dict) -> Plan:
    group = led_group(user, args)
    membership = _member(
        group, TribeGroupMembership.STATUS_PENDING, args["pilot"], "applicant"
    )
    message = _decision_message(args)
    ids = {
        "tribe_id": group.tribe_id,
        "group_id": group.pk,
        "membership_id": membership.pk,
    }
    if args["action"] == "accept":
        names = ("decline_reason", "wait_days")
        if any(args.get(name) for name in names):
            raise misfit("decline_reason and wait_days are for decline.")
        after = "member"
        if message:
            after += f", told: {message}"
        elif group.welcome_note:
            after += ", told the group's welcome note"

        def save():
            # Without a message the site sends the group's welcome note.
            body = {"note": message} if message else {}
            return site_calls.call(
                user, post_membership_approve, body=body, **ids
            )

    else:
        why = args.get("decline_reason", "")
        days = args.get("wait_days", 0)
        if days not in COOLDOWN_DAYS:
            listed = ", ".join(map(str, COOLDOWN_DAYS))
            raise misfit(f"wait_days must be one of {listed}.")
        after = "declined"
        if why:
            after += f": {DECISION_REASONS[why].lower()}"
        after += (
            f"; may apply again after {days} days"
            if days
            else "; may apply again right away"
        )
        if message:
            after += f"; told: {message}"

        def save():
            return site_calls.call(
                user,
                post_membership_deny,
                body={
                    "reason": why,
                    "message": message,
                    "cooldown_days": days,
                },
                **ids,
            )

    def now() -> str:
        status = TribeGroupMembership.objects.values_list(
            "status", flat=True
        ).get(pk=membership.pk)
        return _STATUS.get(status, "not a member")

    return Plan(
        target=f"{pilot_name(membership.user)}'s application to "
        f"{where(group)}",
        before="applied",
        after=after,
        save=save,
        now=now,
        text=message,
        old={"membership_id": membership.pk},
    )


# invite_to_group ---------------------------------------------------------

INVITE = {
    "invite": Action(
        (
            "Did the chief name each of these pilots?",
            "Did the chief agree to the note each of them gets on Discord?",
        ),
        approver=THE_PILOT,
    )
}
_BLOCKED = {
    "member": "is already a member",
    "applied": "has applied already",
    "invited": "has an open invite",
    "declined_recently": "said no to an invite not long ago",
    "on_trial": "is on trial, and the group takes pilots off trial",
    "not_eligible": "can't join this group",
}


def _found(kind: str, wanted: str, rows: list[dict]) -> dict:
    return one_match(
        kind,
        wanted,
        {
            str(row["character_id"]): (row["character_name"], row)
            for row in rows
        },
    )


def _plan_invite(user, args: dict) -> Plan:
    group = led_group(user, args)
    names = names_in(args["pilots"])
    if not 1 <= len(names) <= MAX_INVITES_PER_SEND:
        raise misfit(f"Name 1 to {MAX_INVITES_PER_SEND} pilots.")
    picked = {}
    for name in names:
        rows = site_calls.call(
            user,
            get_invitation_candidates,
            tribe_id=group.tribe_id,
            group_id=group.pk,
            q=name,
        )
        row = _found("pilot", name, rows)
        if row["blocker"]:
            why = _BLOCKED.get(row["blocker"], "can't be invited now")
            raise misfit(f"{row['character_name']} {why}.")
        picked[row["user_id"]] = row["character_name"]
    note = " ".join(args.get("note", "").split())
    listed = ", ".join(sorted(picked.values()))
    return Plan(
        target=f"Invites to {where(group)} for {listed}",
        before="not invited",
        after=f"invited by a Discord message: {listed}. "
        + (f"The note says: {note}" if note else "Without a note."),
        save=lambda: site_calls.call(
            user,
            post_group_invitations,
            tribe_id=group.tribe_id,
            group_id=group.pk,
            payload=SendInvitationsRequest(user_ids=list(picked), note=note),
        ),
        now=lambda: "not invited",
        text=note,
    )


# leave_or_remove_member --------------------------------------------------

LEAVE = {
    "leave": Action(
        ("Did the pilot say they want to leave this group?",),
        approver=THE_PILOT,
    ),
    "remove": Action(
        (
            "Did the chief name this member, and say to remove them?",
            "What does the reason tell the group's other chiefs?",
        ),
        approver=PLAN_SAYS,
    ),
    "mark_inactive": Action(
        (
            "Did the chief name this member, and say they are inactive?",
            "What does the reason tell the group's other chiefs?",
        ),
        approver=PLAN_SAYS,
    ),
}


def _plan_leave(user, args: dict) -> Plan:
    if args["action"] == "leave":
        if args.get("member"):
            raise misfit("leave is for the pilot: leave out member.")
        group = active_group(args)
        membership = _membership(user, group)
        if membership is None or membership.status not in _STATUS:
            raise misfit(f"The pilot isn't in {where(group)}.")
        after, approver = "left the group", THE_PILOT
    else:
        group = led_group(user, args)
        membership = _member(
            group,
            TribeGroupMembership.STATUS_ACTIVE,
            need(args, "member", args["action"]),
            "member",
        )
        if membership.user_id == user.pk:
            # Saved by a chief, it would read as that chief leaving.
            raise misfit("That is the pilot themselves: use leave.")
        after = (
            "removed by a chief"
            if args["action"] == "remove"
            else "out of the group: inactive"
        )
        approver = group_chiefs(group.pk)
    member = membership.user
    return Plan(
        target=f"{pilot_name(member)} in {where(group)}",
        before=_standing(member, group),
        after=after,
        save=lambda: site_calls.call(
            user,
            delete_membership,
            tribe_id=group.tribe_id,
            group_id=group.pk,
            membership_id=membership.pk,
            inactive=args["action"] == "mark_inactive",
        ),
        now=lambda: _standing(member, group),
        approver=approver,
    )


# change_group_rank -------------------------------------------------------

RANK = {
    "create": Action(
        ("Did the chief choose this name for a new rank?",),
        approver=PLAN_SAYS,
    ),
    "give": Action(
        ("Did the chief name this member and this rank?",),
        approver=PLAN_SAYS,
    ),
}
NO_RANK = "none"


def _plan_rank(user, args: dict) -> Plan:
    group = led_group(user, args)
    wanted = " ".join(args["rank"].split())
    ranks = {str(r.pk): (r.name, r) for r in group.ranks.all()}
    if args["action"] == "create":
        if any(
            name.casefold() == wanted.casefold() for name, _ in ranks.values()
        ):
            raise misfit(f"{where(group)} already has a rank {wanted}.")
        if not wanted or wanted.casefold() == NO_RANK:
            raise misfit("A new rank needs a name.")
        return Plan(
            target=f"Rank {wanted} of {where(group)}",
            before="doesn't exist",
            after=f"a rank named {wanted}, without a Discord role",
            save=lambda: site_calls.call(
                user,
                post_group_rank,
                group_id=group.pk,
                payload=RankIn(name=wanted),
            ),
            now=lambda: "doesn't exist",
            text=wanted,
            approver=group_chiefs(group.pk),
        )
    membership = _member(
        group,
        TribeGroupMembership.STATUS_ACTIVE,
        need(args, "member", "give"),
        "member",
    )
    rank = None
    if wanted.casefold() != NO_RANK:
        rank = one_match("rank", wanted, ranks)
        if rank.group_id and not can_manage_structure(user):
            raise misfit(
                f"{rank.name} comes with a Discord role, so only the People "
                "Team can give it."
            )

    def held() -> str:
        found = TribeGroupMembership.objects.select_related("rank").get(
            pk=membership.pk
        )
        return found.rank.name if found.rank else "no rank"

    return Plan(
        target=f"Rank of {pilot_name(membership.user)} in {where(group)}",
        before=held(),
        after=rank.name if rank else "no rank",
        save=lambda: site_calls.call(
            user,
            patch_membership_rank,
            group_id=group.pk,
            membership_id=membership.pk,
            payload=MembershipRankIn(rank_id=rank.pk if rank else None),
        ),
        now=held,
        approver=group_chiefs(group.pk),
    )


# change_tribe_chief ------------------------------------------------------

CHIEF = {
    "set": Action(
        (
            "Did a person on the People Team choose this pilot?",
            "Has the pilot agreed to lead?",
        ),
        approver=SUPERUSERS,
    )
}


def _chief_names(tribe: Tribe, group: TribeGroup | None) -> dict[int, str]:
    if group is None:
        chief = Tribe.objects.select_related("chief").get(pk=tribe.pk).chief
        return {chief.pk: pilot_name(chief)} if chief else {}
    return {
        seat.user_id: pilot_name(seat.user)
        for seat in group.chief_seats.select_related("user")
    }


def _plan_chief(user, args: dict) -> Plan:
    if not can_manage_structure(user):
        raise misfit("Only the People Team changes chiefs.")
    tribe, group = _seat(args)
    chiefs = _chief_names(tribe, group)

    def words(names) -> str:
        return ", ".join(sorted(names)) or "nobody"

    rows = site_calls.call(
        user,
        get_chief_candidates,
        q=args["pilot"],
        **({"tribe_group_id": group.pk} if group else {}),
    )
    new = _found("pilot", args["pilot"], rows)
    replaces = None
    if args.get("replaces"):
        if group is None:
            raise misfit("A tribe has one chief: leave out replaces.")
        replaces = one_match(
            "chief",
            args["replaces"],
            {str(pk): (name, pk) for pk, name in chiefs.items()},
        )
    after = {} if group is None else dict(chiefs)
    after.pop(replaces, None)
    after[new["user_id"]] = new["character_name"]

    def save():
        payload = SetChiefRequest(
            user_id=new["user_id"], replaces_user_id=replaces
        )
        if group is None:
            return site_calls.call(
                user, put_tribe_chief, tribe_id=tribe.pk, payload=payload
            )
        return site_calls.call(
            user,
            put_group_chief,
            tribe_id=tribe.pk,
            group_id=group.pk,
            payload=payload,
        )

    return Plan(
        target=f"Chiefs of {where(group) if group else tribe.name}",
        before=words(chiefs.values()),
        after=words(after.values()),
        save=save,
        now=lambda: words(_chief_names(tribe, group).values()),
    )


_TRIBE_ID = whole_id("The tribe, from get_tribe.")
_SEAT_GROUP = whole_id(
    "The group, from get_tribe, section groups. Leave it out for the chief "
    "of the whole tribe."
)

MEMBER_TOOLS = (
    ChangeTool(
        "apply_to_tribe",
        AgentArea.TRIBES,
        "Apply to a tribe group, answer an invite to one, or change which of "
        "the pilot's characters are in it.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", APPLY),
            "characters": text(
                "The pilot's characters, separated by commas. One for "
                "add_character and remove_character; none for "
                "decline_invite.",
                1000,
            ),
        },
        ("group_id", "action"),
        "action",
        APPLY,
        _plan_apply,
        ("group_id", "action"),
    ),
    ChangeTool(
        "volunteer_as_chief",
        AgentArea.TRIBES,
        "Offer to lead a tribe or group that looks for a chief, or step "
        "down. Naming a successor is done on the site.",
        {
            "tribe_id": _TRIBE_ID,
            "group_id": _SEAT_GROUP,
            "action": choice_of("What to do.", VOLUNTEER),
            "note": text(
                "For volunteer: why, in the pilot's own words.",
                TribeChiefVolunteer.NOTE_MAX_LENGTH,
            ),
        },
        ("tribe_id", "action"),
        "action",
        VOLUNTEER,
        _plan_volunteer,
        ("tribe_id", "group_id", "action"),
    ),
    ChangeTool(
        "decide_tribe_application",
        AgentArea.TRIBES,
        "For a group's chiefs: accept or decline one pilot who applied "
        "(list_group_applicants). The pilot gets a Discord message.",
        {
            "group_id": GROUP_ID,
            "pilot": text("The applicant's main character.", 100),
            "action": choice_of("What the chief decided.", DECIDE),
            "message": text(
                "What to tell the pilot. For accept, the group's welcome "
                "note when left out.",
                MESSAGE_MAX,
            ),
            "decline_reason": choice_of("For decline: why.", DECISION_REASONS),
            "wait_days": {
                "type": "integer",
                "description": "For decline: days before they may apply "
                f"again: {', '.join(map(str, COOLDOWN_DAYS))}. 0 when left "
                "out.",
                "minimum": 0,
                "maximum": max(COOLDOWN_DAYS),
            },
        },
        ("group_id", "pilot", "action"),
        "action",
        DECIDE,
        _plan_decision,
        ("group_id", "pilot", "action"),
    ),
    ChangeTool(
        "invite_to_group",
        AgentArea.TRIBES,
        "For a group's chiefs: invite pilots to the group by Discord "
        "message.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", INVITE),
            "pilots": text(
                "Their main characters, separated by commas: at most "
                f"{MAX_INVITES_PER_SEND}.",
                1000,
            ),
            "note": text(
                "A note in the invite.", TribeGroupInvitation.NOTE_MAX_LENGTH
            ),
        },
        ("group_id", "action", "pilots"),
        "action",
        INVITE,
        _plan_invite,
        ("group_id", "pilots"),
    ),
    ChangeTool(
        "leave_or_remove_member",
        AgentArea.TRIBES,
        "Leave a tribe group or take back an application. For its chiefs: "
        "remove a member, or mark them inactive.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", LEAVE),
            "member": text(
                "For remove and mark_inactive: the member's main character.",
                100,
            ),
        },
        ("group_id", "action"),
        "action",
        LEAVE,
        _plan_leave,
        ("group_id", "action", "member"),
    ),
    ChangeTool(
        "change_group_rank",
        AgentArea.TRIBES,
        "For a group's chiefs: create a rank, or give a member one. A rank's "
        "Discord role is set on the site.",
        {
            "group_id": GROUP_ID,
            "action": choice_of("What to do.", RANK),
            "rank": text(
                "The rank's name. For give, none takes the rank away.", 100
            ),
            "member": text("For give: the member's main character.", 100),
        },
        ("group_id", "action", "rank"),
        "action",
        RANK,
        _plan_rank,
        ("group_id", "action", "rank"),
    ),
    ChangeTool(
        "change_tribe_chief",
        AgentArea.TRIBES,
        "For the People Team: make a pilot chief of a tribe or group. A "
        "group can have several chiefs; replaces swaps one.",
        {
            "tribe_id": _TRIBE_ID,
            "group_id": _SEAT_GROUP,
            "action": choice_of("What to do.", CHIEF),
            "pilot": text("The new chief's main character.", 100),
            "replaces": text(
                "For a group: the chief who leaves the seat.", 100
            ),
        },
        ("tribe_id", "action", "pilot"),
        "action",
        CHIEF,
        _plan_chief,
        ("tribe_id", "group_id", "pilot"),
    ),
)
