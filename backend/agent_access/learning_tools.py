"""Learning tools that change something (#3850, step 6): classes with a
mentor, and the Learning Center's guides, certificates and mentors.

Each saves with the website's own endpoint, which decides who may.
"""

from __future__ import annotations

import hashlib
from datetime import datetime

from django.db.models import Q

from eveonline.models import EveCharacter
from learning import manage
from learning.endpoints.mentors.delete_class_teach import delete_class_teach
from learning.endpoints.mentors.get_admin import get_admin
from learning.endpoints.mentors.get_class import get_class
from learning.endpoints.mentors.get_class_edit import get_class_edit
from learning.endpoints.mentors.get_home import get_home
from learning.endpoints.mentors.get_request_slots import get_request_slots
from learning.endpoints.mentors.post_admin_mentor import post_admin_mentor
from learning.endpoints.mentors.post_apply import post_apply
from learning.endpoints.mentors.post_class import post_class
from learning.endpoints.mentors.post_class_teach import post_class_teach
from learning.endpoints.mentors.post_request import post_request
from learning.endpoints.mentors.post_request_accept import post_request_accept
from learning.endpoints.mentors.post_request_cancel import post_request_cancel
from learning.endpoints.mentors.post_request_feedback import (
    post_request_feedback,
)
from learning.endpoints.mentors.post_request_pass import post_request_pass
from learning.endpoints.mentors.post_request_reschedule import (
    post_request_reschedule,
)
from learning.endpoints.mentors.put_admin_class_status import (
    put_admin_class_status,
)
from learning.endpoints.mentors.put_admin_mentor_status import (
    put_admin_mentor_status,
)
from learning.endpoints.mentors.put_class_edit import put_class_edit
from learning.manage_schemas import (
    ManageAwardRequest,
    ManageCertificateRequest,
    ManageLearningRequest,
)
from learning.mentors.schemas import (
    AcceptMentorRequestBody,
    CreateMentorRequestBody,
    InviteTeacherBody,
    MentorApplyBody,
    MentorClassBody,
    MentorClassStatusBody,
    MentorFeedbackBody,
    MentorStatusBody,
)
from learning.models import (
    MentorClass,
    MentorClassTeacher,
    MentorProfile,
    MentorRequest,
    UserCertificateAward,
)
from learning.mentors.service import is_full
from timezones.brackets import BRACKETS_BY_CODE

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .plans import edit, eve_moment, eve_time, given, listed, whole
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import NOT_FOUND, SiteRefused

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_MINUTES = 600


# The tribe group that runs the Learning Center; its chiefs approve.
THINKSPEAK = "pulse.thinkspeak"


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


def _by_chiefs(*questions: str) -> Action:
    return Action(questions, approver=THINKSPEAK)


# Classes with a mentor -----------------------------------------------------


def _class_named(slug: str) -> MentorClass:
    found = MentorClass.objects.filter(slug=slug.strip()).first()
    if found is None:
        raise SiteRefused(NOT_FOUND)
    return found


def _request_of(user, args: dict, verb: str) -> MentorRequest:
    """The pilot's own class request, as the one who asked or the mentor."""
    if "request_id" not in args:
        raise misfit(f"{verb} needs request_id.")
    found = (
        MentorRequest.objects.select_related("mentor_class", "mentor")
        .filter(pk=args["request_id"])
        .filter(Q(pilot=user) | Q(mentor__user=user))
        .first()
    )
    if found is None:
        raise SiteRefused(NOT_FOUND)
    return found


def _booked(moment: datetime, bring: str) -> str:
    return f"booked for {eve_time(moment)}" + (
        f", bring list {_mark(bring)}" if bring else ""
    )


def _mark(words: str) -> str:
    """Another pilot's words, by a fingerprint: a state isn't the place for
    text that nobody marked as written by a person."""
    return hashlib.sha256(words.encode()).hexdigest()[:8]


def _state(request_id: int) -> str:
    """Where a request stands. Passed on is one answer: whether another
    mentor fits is known only once it is done."""
    req = MentorRequest.objects.get(pk=request_id)
    if req.status in (req.STATUS_PASSED, req.STATUS_EXPIRED):
        return "passed on"
    if req.status == req.STATUS_BOOKED and req.starts_at:
        return _booked(req.starts_at, req.bring)
    return req.get_status_display().lower()


def _answer_given(request_id: int, as_mentor: bool) -> str:
    req = MentorRequest.objects.get(pk=request_id)
    if as_mentor:
        # "We moved it" opens the request again, without its time.
        return req.get_mentor_outcome_display() or "no answer"
    return req.get_pilot_rating_display() or "no answer"


def _on_request(req: MentorRequest, after: str, save, **more) -> Plan:
    return Plan(
        target=f"Class request {req.pk}",
        before=_state(req.pk),
        after=after,
        save=save,
        now=lambda: _state(req.pk),
        **{"about": {"class": req.mentor_class.title}, **more},
    )


def _plan_cancel(user, req: MentorRequest) -> Plan:
    return _on_request(
        req,
        "cancelled",
        lambda: site_calls.call(user, post_request_cancel, request_id=req.pk),
    )


OUTCOME_NEXT = {
    MentorRequest.OUTCOME_DONE: "The class closes as done.",
    MentorRequest.OUTCOME_ANOTHER: "The class closes as done.",
    MentorRequest.OUTCOME_NO_SHOW: "The class closes as a no-show.",
    MentorRequest.OUTCOME_MOVED: "The booked time is cleared, and the mentor "
    "picks a new one.",
}


def _plan_how_it_went(user, args: dict, req: MentorRequest) -> Plan:
    as_mentor = req.mentor.user_id == user.pk
    choices = dict(req.OUTCOME_CHOICES if as_mentor else req.RATING_CHOICES)
    answer = need(args, "answer", "how_it_went")
    if answer not in choices:
        raise misfit(
            f"answer is one of {', '.join(choices)} for this pilot's side."
        )
    note = args.get("note", "").strip()
    return Plan(
        target=f"How class request {req.pk} went",
        before=_answer_given(req.pk, as_mentor),
        after=choices[answer],
        save=lambda: site_calls.call(
            user,
            post_request_feedback,
            request_id=req.pk,
            payload=MentorFeedbackBody(answer=answer, note=note),
        ),
        now=lambda: _answer_given(req.pk, as_mentor),
        about={
            "class": req.mentor_class.title,
            "note": note,
            "who_reads_it": "Alliance leadership. It can't be changed after.",
            **({"next": OUTCOME_NEXT[answer]} if as_mentor else {}),
        },
        text=note,
    )


def _timezones(value: str) -> list[str]:
    codes = [code.upper() for code in listed(value)]
    for code in codes:
        if code not in BRACKETS_BY_CODE:
            raise misfit(
                f"{code} isn't a timezone here. There is: "
                f"{', '.join(BRACKETS_BY_CODE)}."
            )
    return codes


def _days(value: str) -> list[int]:
    names = [day.lower()[:3] for day in listed(value)]
    if any(name not in DAYS for name in names):
        raise misfit(f"days are any of {', '.join(DAYS)}.")
    return sorted({DAYS.index(name) for name in names})


def _my_request(user, class_id: int) -> str:
    req = (
        MentorRequest.objects.filter(
            pilot=user,
            mentor_class_id=class_id,
            status__in=MentorRequest.OPEN_STATUSES,
        )
        .order_by("-pk")
        .first()
    )
    if req is None:
        return "not asked"
    return f"asked, with mentor {req.mentor_id}"


def _plan_ask(user, args: dict) -> Plan:
    detail = site_calls.call(
        user, get_class, slug=need(args, "class", "ask").strip()
    )
    mentors = {
        str(card["mentor_id"]): (card["person"]["name"], card)
        for card in detail["mentors"]
        if not card["is_you"]
    }
    mentor = one_match("mentor", need(args, "mentor", "ask"), mentors)
    # What the site fills in: when this pilot usually plays.
    usual = site_calls.call(user, get_home)["availability"]
    weekday = (
        _timezones(args["timezones"])
        if "timezones" in args
        else usual["weekday_brackets"]
    )
    weekend = (
        _timezones(args["weekend_timezones"])
        if "weekend_timezones" in args
        else weekday if "timezones" in args else usual["weekend_brackets"]
    )
    days = _days(args["days"]) if "days" in args else usual["days"]
    note = args.get("note", "").strip()
    class_id = detail["id"]
    before = _my_request(user, class_id)
    if before != "not asked":
        raise SiteRefused("You already have this class asked or booked.")
    unmet = [r["label"] for r in detail["requirements"] if not r["met"]]
    if unmet:
        raise SiteRefused(f"You don't meet: {'; '.join(unmet)}.")
    if is_full(MentorProfile.objects.get(pk=mentor["mentor_id"])):
        raise SiteRefused("That mentor is full this week. Try another.")
    return Plan(
        target=f"The class {detail['title']}",
        before=before,
        after=f"asked, with mentor {mentor['mentor_id']}",
        save=lambda: site_calls.call(
            user,
            post_request,
            payload=CreateMentorRequestBody(
                mentor_id=mentor["mentor_id"],
                class_id=class_id,
                note=note,
                weekday_brackets=weekday,
                weekend_brackets=weekend,
                days=days,
            ),
        ),
        now=lambda: _my_request(user, class_id),
        about={
            "mentor": mentor["person"]["name"],
            "weekdays": ", ".join(weekday) or "none",
            "weekends": ", ".join(weekend) or "none",
            "days": ", ".join(DAYS[day] for day in days) or "none",
            "requirements": [
                {"label": row["label"], "met": row["met"]}
                for row in detail["requirements"]
            ],
            "note": note,
            "tells": "The mentor gets a Discord message.",
        },
        text=note,
    )


BOOK_ACTIONS = {
    "ask": _right_away(
        "Did the pilot pick this mentor?",
        "Are these the evenings the pilot plays?",
    ),
    "cancel": _right_away("Did the pilot say they won't take this class?"),
    "how_it_went": _right_away(
        "What did the pilot say about the class, in their own words?"
    ),
}


def _plan_book(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "ask":
        return _plan_ask(user, args)
    req = _request_of(user, args, verb)
    if req.pilot_id != user.pk:
        raise misfit("The pilot is this class's mentor: use teach_a_class.")
    if verb == "cancel":
        return _plan_cancel(user, req)
    return _plan_how_it_went(user, args, req)


# Teaching ------------------------------------------------------------------

TEACH_ACTIONS = {
    "apply": _right_away("Did the pilot ask to become a mentor?"),
    "accept": _right_away(
        "Did the pilot pick this time, and do they know it is EVE time?"
    ),
    "move": _right_away(
        "Did the pilot pick this time, and do they know it is EVE time?",
        "Has the other pilot agreed to move it?",
    ),
    "pass": _right_away("Did the pilot say they can't take this one?"),
    "cancel": _right_away("Did the pilot say to cancel this class?"),
    "how_it_went": _right_away(
        "What did the pilot say about the class, in their own words?"
    ),
    "teach": _right_away("Did the pilot say they want to teach this class?"),
    "stop_teaching": _right_away(
        "Does the pilot know requests already asked or booked stay theirs?"
    ),
}


def _teaches(user, class_id: int) -> str:
    status = (
        MentorClassTeacher.objects.filter(
            mentor_class_id=class_id, mentor__user=user
        )
        .values_list("status", flat=True)
        .first()
    )
    return {
        None: "not taught by this pilot",
        MentorClassTeacher.STATUS_ACCEPTED: "taught by this pilot",
    }.get(status, "this pilot is invited to teach it")


def _plan_teaching(user, args: dict, verb: str) -> Plan:
    mentor_class = _class_named(need(args, "class", verb))
    title = mentor_class.title
    if not mentor_class.teachers.filter(mentor__user=user).exists():
        # A draft is there only for who may see it.
        found = site_calls.call(user, get_class, slug=mentor_class.slug)
        title = found["title"]
    function = post_class_teach if verb == "teach" else delete_class_teach
    return Plan(
        target=f"The class {title}",
        before=_teaches(user, mentor_class.pk),
        after=(
            "taught by this pilot"
            if verb == "teach"
            else "not taught by this pilot"
        ),
        save=lambda: site_calls.call(user, function, class_id=mentor_class.pk),
        now=lambda: _teaches(user, mentor_class.pk),
    )


def _mentor_status(user) -> str:
    profile = MentorProfile.objects.filter(user=user).first()
    return profile.get_status_display() if profile else "not asked"


def _plan_apply(user, args: dict) -> Plan:
    note = args.get("note", "").strip()
    profile = MentorProfile.objects.filter(user=user).first()
    if profile and profile.status in (
        MentorProfile.STATUS_APPLIED,
        MentorProfile.STATUS_APPROVED,
    ):
        raise SiteRefused("This pilot has already asked, or is a mentor.")
    return Plan(
        target="Mentoring",
        before=_mentor_status(user),
        after=dict(MentorProfile.STATUS_CHOICES)[MentorProfile.STATUS_APPLIED],
        save=lambda: site_calls.call(
            user, post_apply, payload=MentorApplyBody(note=note)
        ),
        now=lambda: _mentor_status(user),
        about={"note": note, "next": "A learning manager looks at it."},
        text=note,
    )


def _plan_time(user, args: dict, req: MentorRequest, verb: str) -> Plan:
    times = site_calls.call(user, get_request_slots, request_id=req.pk)
    if "starts_at" not in args:
        raise misfit(
            f"{verb} needs starts_at. Both pilots play at: "
            f"{', '.join(times['slots'][:6]) or 'no shared time'}."
        )
    moment = eve_moment(args, "starts_at")
    bring = args.get("bring", req.bring if verb == "move" else "").strip()
    payload = AcceptMentorRequestBody(starts_at=moment, bring=bring)
    function = (
        post_request_accept if verb == "accept" else post_request_reschedule
    )
    return _on_request(
        req,
        _booked(moment, bring),
        lambda: site_calls.call(
            user, function, request_id=req.pk, payload=payload
        ),
        about={
            "class": req.mentor_class.title,
            "bring": bring,
            "both_play_at": times["slots"][:12],
            "tells": "Both pilots get a Discord message with the time.",
        },
        text=bring,
    )


def _plan_teach(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "apply":
        return _plan_apply(user, args)
    if verb in ("teach", "stop_teaching"):
        return _plan_teaching(user, args, verb)
    req = _request_of(user, args, verb)
    if req.mentor.user_id != user.pk:
        raise misfit("The pilot asked for this class: use book_a_class.")
    if verb == "cancel":
        return _plan_cancel(user, req)
    if verb == "how_it_went":
        return _plan_how_it_went(user, args, req)
    if verb == "pass":
        return _on_request(
            req,
            "passed on",
            lambda: site_calls.call(
                user, post_request_pass, request_id=req.pk
            ),
            about={
                "class": req.mentor_class.title,
                "next": "It goes to the next mentor who fits. If nobody "
                "does, the pilot is told.",
            },
        )
    return _plan_time(user, args, req, verb)


# Learning managers ---------------------------------------------------------

CLASS_ACTIONS = {
    "create": _by_chiefs(
        "Is there no class like it yet?",
        "Who will teach it?",
    ),
    "edit": _by_chiefs(
        "Does what is taught still match the title and the requirements?",
    ),
    "publish": _by_chiefs(
        "Does it have a mentor who teaches it?",
        "Has a person read the summary and the outline?",
    ),
    "hide": _by_chiefs(
        "What happens to the pilots who asked for or booked it?",
    ),
}
CLASS_STATUS = {
    "publish": MentorClass.STATUS_PUBLISHED,
    "hide": MentorClass.STATUS_HIDDEN,
}


def _requirements(value: str) -> list[dict]:
    rows = []
    for line in value.splitlines():
        if line.strip():
            kind, _, wanted = line.partition(":")
            rows.append({"kind": kind.strip(), "value": wanted.strip()})
    return rows


def _requirement_lines(rows: list[dict]) -> list[str]:
    return [
        f"{r['kind']}: {r['value']}" if r["value"] else r["kind"] for r in rows
    ]


def _class_changes(args: dict) -> dict:
    changes = given(args, "title", "summary", "outline", "where")
    if "minutes" in args:
        changes["minutes"] = args["minutes"]
    if "requirements" in args:
        changes["requirements"] = _requirement_lines(
            _requirements(args["requirements"])
        )
    return changes


def _class_text(row: dict) -> str:
    """A whole class, for the chief who approves it."""
    row = {**row, "requirements": _requirement_lines(row["requirements"])}
    return "\n".join(
        f"{name}: {whole(row[name])}"
        for name in (
            "title",
            "summary",
            "outline",
            "minutes",
            "where",
            "requirements",
        )
    )


def _plan_new_class(user, args: dict) -> Plan:
    # Refuses whoever may not see the managers' list.
    site_calls.call(user, get_admin)
    values = _class_changes(args)
    title = need(values, "title", "create")

    def now() -> str:
        found = MentorClass.objects.filter(title=title).exists()
        return after if found else "not there"

    body = dict(values)
    if "requirements" in args:
        body["requirements"] = _requirements(args["requirements"])
    payload = MentorClassBody(**body)
    after = "a draft\n" + _class_text(payload.dict())
    return Plan(
        target=f"A class called {title}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(user, post_class, payload=payload),
        now=now,
        about={"it_will_be": values, "status": "A draft, until published."},
        text="\n".join(str(v) for v in values.values()),
    )


def _plan_class(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "create":
        return _plan_new_class(user, args)
    mentor_class = _class_named(need(args, "class", verb))

    def saved() -> dict:
        return site_calls.call(user, get_class_edit, class_id=mentor_class.pk)

    now = saved()
    target = f"The class {now['title']}"
    if verb in CLASS_STATUS:
        status = CLASS_STATUS[verb]
        return edit(
            target,
            saved,
            {"status": status},
            lambda: site_calls.call(
                user,
                put_admin_class_status,
                class_id=mentor_class.pk,
                payload=MentorClassStatusBody(status=status),
            ),
            in_full=True,
            more_to_read=_class_text(now) if verb == "publish" else "",
        )

    def read() -> dict:
        data = saved()
        return {
            **data,
            "requirements": _requirement_lines(data["requirements"]),
        }

    changes = _class_changes(args)

    def save():
        # The site saves the whole class: what isn't asked for stays as is.
        body = {
            name: value
            for name, value in {**saved(), **changes}.items()
            if name in MentorClassBody.model_fields
        }
        if "requirements" in args:
            body["requirements"] = _requirements(args["requirements"])
        site_calls.call(
            user,
            put_class_edit,
            class_id=mentor_class.pk,
            payload=MentorClassBody(**body),
        )

    return edit(
        target,
        read,
        changes,
        save,
        in_full=True,
        text="\n".join(str(v) for v in changes.values()),
    )


MENTOR_ACTIONS = {
    "approve": _by_chiefs(
        "Has this pilot asked to mentor?",
        "What speaks for them as a mentor?",
    ),
    "decline": _by_chiefs(
        "Why not, and who tells the pilot?",
    ),
    "remove": _by_chiefs(
        "What happens to the classes they have been asked for or booked?",
    ),
}
MENTOR_STATUS = {
    "approve": MentorProfile.STATUS_APPROVED,
    "decline": MentorProfile.STATUS_DECLINED,
    "remove": MentorProfile.STATUS_REMOVED,
}


def _plan_mentor(user, args: dict) -> Plan:
    verb = args["action"]
    status = MENTOR_STATUS[verb]
    admin = site_calls.call(user, get_admin)
    rows = {
        str(row["mentor_id"]): (row["person"]["name"], row)
        for row in [*admin["applications"], *admin["mentors"]]
    }
    wanted = args["pilot"]
    if verb == "approve":
        known = any(
            wanted.strip().casefold() in (key, name.casefold())
            for key, (name, _) in rows.items()
        )
        if not known:
            return _plan_new_mentor(user, wanted.strip())
    row = one_match("mentor", wanted, rows)

    def now() -> str:
        return MentorProfile.objects.get(
            pk=row["mentor_id"]
        ).get_status_display()

    return Plan(
        target=f"{row['person']['name']} as a mentor",
        before=now(),
        after=dict(MentorProfile.STATUS_CHOICES)[status],
        save=lambda: site_calls.call(
            user,
            put_admin_mentor_status,
            mentor_id=row["mentor_id"],
            payload=MentorStatusBody(status=status),
        ),
        now=now,
        about={"their_note": {site_calls.WRITTEN: row["application_note"]}},
    )


def _plan_new_mentor(user, name: str) -> Plan:
    """A pilot who hasn't asked, by the exact name of their main."""
    pilots = EveCharacter.objects.filter(
        character_name__iexact=name, eveplayer__isnull=False
    )
    main = pilots.select_related("user").first()
    if main is None or main.user is None:
        raise SiteRefused(f"No pilot with the main character {name}.")
    approved = dict(MentorProfile.STATUS_CHOICES)[
        MentorProfile.STATUS_APPROVED
    ]
    return Plan(
        target=f"{main.character_name} as a mentor",
        before=_mentor_status(main.user),
        after=approved,
        save=lambda: site_calls.call(
            user,
            post_admin_mentor,
            payload=InviteTeacherBody(character_name=main.character_name),
        ),
        now=lambda: _mentor_status(main.user),
        about={"asked": "This pilot hasn't asked to be a mentor."},
    )


GUIDE_ACTIONS = {
    "edit": _right_away(
        "Does the text still say what the guide itself says?",
    )
}


def _guides(user) -> dict:
    return {
        row["slug"]: (row["title"], row)
        for row in site_calls.call(user, manage.list_guides)
    }


def _plan_guide(user, args: dict) -> Plan:
    slug = one_match("guide", args["guide"], _guides(user))["slug"]
    changes = given(args, "title", "summary")
    if "minutes" in args:
        changes["estimated_minutes"] = args["minutes"]

    def read() -> dict:
        return _guides(user)[slug][1]

    def save():
        body = {
            name: value
            for name, value in {**read(), **changes}.items()
            if name in ManageLearningRequest.model_fields
        }
        site_calls.call(
            user,
            manage.update_guide,
            slug=slug,
            payload=ManageLearningRequest(**body),
        )

    return edit(
        f"The guide {read()['title']}",
        read,
        changes,
        save,
        text="\n".join(str(v) for v in changes.values()),
    )


CERTIFICATE_ACTIONS = {
    "edit": _right_away(
        "Do pilots who are half way still have a fair way to finish it?",
    )
}


def _certificates(user) -> dict:
    return {
        row["slug"]: (row["title"], row)
        for row in site_calls.call(user, manage.list_certificates)
    }


def _plan_certificate(user, args: dict) -> Plan:
    slug = one_match("certificate", args["certificate"], _certificates(user))[
        "slug"
    ]
    changes = given(args, "title", "summary")
    if "guides" in args:
        guides = _guides(user)
        changes["learning_slugs"] = [
            one_match("guide", name, guides)["slug"]
            for name in listed(args["guides"])
        ]

    def read() -> dict:
        return _certificates(user)[slug][1]

    def save():
        body = {
            name: value
            for name, value in {**read(), **changes}.items()
            if name in ManageCertificateRequest.model_fields
        }
        site_calls.call(
            user,
            manage.update_certificate,
            slug=slug,
            payload=ManageCertificateRequest(**body),
        )

    return edit(
        f"The certificate {read()['title']}",
        read,
        changes,
        save,
        text="\n".join(given(args, "title", "summary").values()),
    )


AWARD_ACTIONS = {
    "give": _by_chiefs(
        "Which of its guides or classes has the pilot not done?",
        "Why should they have it anyway?",
    ),
    "take_back": _by_chiefs(
        "Why should the pilot lose it?",
        "Who has told them?",
    ),
}


def _plan_award(user, args: dict) -> Plan:
    certificate = one_match(
        "certificate", args["certificate"], _certificates(user)
    )
    name = args["pilot"].strip()
    character = (
        EveCharacter.objects.filter(
            character_name__iexact=name, user__isnull=False
        )
        .select_related("user")
        .first()
    )
    if character is None:
        raise SiteRefused("No pilot has a character by that name.")
    note = args["note"].strip()
    if not note:
        raise misfit("note says why, and it is kept with the certificate.")
    give = args["action"] == "give"
    # Whoever approves it reads why.
    after = f"{'has it' if give else 'does not have it'}, because: {note}"

    def now() -> str:
        has = UserCertificateAward.objects.filter(
            user=character.user, certificate_id=certificate["id"]
        ).exists()
        if has == give:
            return after
        return "has it" if has else "does not have it"

    return Plan(
        target=f"The certificate {certificate['title']} for "
        f"{character.character_name}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(
            user,
            manage.award_certificate if give else manage.revoke_certificate,
            payload=ManageAwardRequest(
                character_name=character.character_name,
                certificate_slug=certificate["slug"],
                reason=note,
            ),
        ),
        now=now,
        about={"note": note},
        text=note,
    )


CLASS = text("The class's slug, from find_a_mentor.", 100)
REQUEST = whole_id("The class request, from find_a_mentor.")
NOTE = text("A few words for the other pilot, or about how it went.", 1000)
LEARNING_TOOLS = (
    ChangeTool(
        "book_a_class",
        AgentArea.LEARNING,
        "A class with a mentor, for the pilot: ask one mentor for it, "
        "cancel it, or say how it went. find_a_mentor lists classes, "
        "mentors and the pilot's requests.",
        {
            "action": choice_of("What to do.", BOOK_ACTIONS),
            "class": CLASS,
            "mentor": text("For ask: the mentor, by name or mentor_id."),
            "timezones": text(
                "For ask: when the pilot plays on weekdays, such as USTZ, "
                "EUTZ. Left out: what the site knows."
            ),
            "weekend_timezones": text(
                "For ask: the same for weekends. Left out: as on weekdays."
            ),
            "days": text("For ask: evenings the pilot plays: mon, tue, sat."),
            "request_id": REQUEST,
            "answer": text(
                "For how_it_went: really (it really helped), bit, not or "
                "didnt_happen.",
                20,
            ),
            "note": NOTE,
        },
        ("action",),
        "action",
        BOOK_ACTIONS,
        _plan_book,
        ("class", "request_id"),
    ),
    ChangeTool(
        "teach_a_class",
        AgentArea.LEARNING,
        "For mentors: accept a request with a time, move or cancel a class, "
        "pass a request on, say how it went, or start or stop teaching a "
        "class. apply asks to become a mentor. find_a_mentor, section "
        "requests, lists what waits.",
        {
            "action": choice_of("What to do.", TEACH_ACTIONS),
            "request_id": REQUEST,
            "starts_at": text(
                "For accept and move: when, in EVE time: 2027-01-05 20:00. "
                "find_a_mentor, section times, has what suits both.",
                40,
            ),
            "bring": text("For accept and move: what the pilot brings."),
            "class": CLASS,
            "answer": text(
                "For how_it_went: done, another (needs another class), "
                "no_show or moved.",
                20,
            ),
            "note": NOTE,
        },
        ("action",),
        "action",
        TEACH_ACTIONS,
        _plan_teach,
        ("request_id", "class"),
    ),
    ChangeTool(
        "change_class",
        AgentArea.LEARNING,
        "For learning managers: write, edit, publish or hide a class that "
        "mentors teach. Thinkspeak's chiefs approve it.",
        {
            "action": choice_of("What to do.", CLASS_ACTIONS),
            "class": CLASS,
            "title": text("Its title.", 120),
            "summary": text("What pilots learn, in a few sentences.", 2000),
            "outline": text("What the class covers, one point a line.", 4000),
            "minutes": {
                "type": "integer",
                "description": "How long it takes.",
                "minimum": 15,
                "maximum": 180,
            },
            "where": choice_of(
                "Where it happens.", dict(MentorClass.WHERE_CHOICES)
            ),
            "requirements": text(
                "What a pilot needs first, one a line as kind: value. The "
                "kinds are in get_settings, section class_options.",
                1000,
            ),
        },
        ("action",),
        "action",
        CLASS_ACTIONS,
        _plan_class,
        ("class", "title"),
    ),
    ChangeTool(
        "decide_mentor",
        AgentArea.LEARNING,
        "For learning managers: approve, decline or remove a mentor. "
        "Thinkspeak's chiefs approve it.",
        {
            "action": choice_of("What to do.", MENTOR_ACTIONS),
            "pilot": text(
                "The pilot's main character, or the mentor_id from "
                "get_settings, section mentors."
            ),
        },
        ("action", "pilot"),
        "action",
        MENTOR_ACTIONS,
        _plan_mentor,
        ("pilot",),
    ),
    ChangeTool(
        "change_guide",
        AgentArea.LEARNING,
        "For learning managers: a guide's title, summary and length in the "
        "Learning Center. Its link stays as it is.",
        {
            "action": choice_of("What to do.", GUIDE_ACTIONS),
            "guide": text("The guide, by title or slug."),
            "title": text("A new title.", 250),
            "summary": text("A new summary.", 2000),
            "minutes": {
                "type": "integer",
                "description": "How long it takes to read.",
                "minimum": 1,
                "maximum": MAX_MINUTES,
            },
        },
        ("action", "guide"),
        "action",
        GUIDE_ACTIONS,
        _plan_guide,
        ("guide",),
    ),
    ChangeTool(
        "change_certificate",
        AgentArea.LEARNING,
        "For learning managers: a certificate's title, summary and guides.",
        {
            "action": choice_of("What to do.", CERTIFICATE_ACTIONS),
            "certificate": text("The certificate, by title or slug."),
            "title": text("A new title.", 250),
            "summary": text("A new summary.", 2000),
            "guides": text(
                "Every guide it has, in order: slugs, comma-separated. One "
                "left out is taken off.",
                2000,
            ),
        },
        ("action", "certificate"),
        "action",
        CERTIFICATE_ACTIONS,
        _plan_certificate,
        ("certificate",),
    ),
    ChangeTool(
        "change_certificate_award",
        AgentArea.LEARNING,
        "For learning managers: give one pilot a certificate, or take it "
        "back. Thinkspeak's chiefs approve it.",
        {
            "action": choice_of("What to do.", AWARD_ACTIONS),
            "certificate": text("The certificate, by title or slug."),
            "pilot": text("One of the pilot's characters, by its full name."),
            "note": text("Why, kept with the certificate.", 500),
        },
        ("action", "certificate", "pilot", "note"),
        "action",
        AWARD_ACTIONS,
        _plan_award,
        ("certificate", "pilot"),
    ),
)
