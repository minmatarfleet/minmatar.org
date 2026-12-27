"""The rule check every change by an assistant passes (#3850, step 2).

A change tool is called twice. The first call previews: it saves nothing and
answers what would change, the action's questions and a one-time code. The
second sends the same change with the code, the current value, a reason and
an answer to each question. `run()` checks all of it here, in code, and only
then saves through the website's own endpoint function.

A refusal by a rule is a tool error that names the rule, what is saved now
and the next call that would pass. It never counts toward ending the
sign-in: only calling a tool the pilot isn't offered does.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Callable
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from app.profanity import find_profanity
from audit.helpers import with_assistant
from manage_hub.assistant_actions import (
    SUPERUSERS,
    ActionRefused,
    needs_approval,
)
from manage_hub.assistant_requests import (
    THE_PILOT,
    Ask,
    change_settings,
    would_save,
)
from manage_hub.assistant_safety import (
    ASKS_FOR,
    TURNED_DOWN_LIMIT,
    TURNED_DOWN_WITHIN,
    UNDONE_LIMIT,
    asks_until,
    stopped,
)

from . import drafts, oauth, one_offs
from .models import AgentChange, AgentPilotCall, AgentPilotSettings
from .refusals import (
    A_DAY,
    APPROVAL,
    CHECKLIST,
    CLEAN_TEXT,
    CURRENT_VALUE,
    NO_CHANGE,
    ONE_TARGET,
    PREVIEW_FIRST,
    REASON,
    SITE,
    TRUST,
    RuleRefused,
)
from .site_calls import SiteRefused

logger = logging.getLogger(__name__)

# A link needs no https:// to be followed or copied.
LINKS = re.compile(
    r"[a-z][\w+.-]*:\\*//[^\s<>()\[\]]+"
    r"|(?<![\w:/])//[^\s<>()\[\]]+"
    r"|\b(?:mailto|javascript|data):\S+"
    r"|(?<![\w@./-])(?:[\w-]+\.)+[a-z]{2,}/[^\s<>()\[\]]*"
    r"|(?<![\w@./-])www\.[^\s<>()\[\]]+"
    r"|(?<![\w@./-])(?:[\w-]+\.)+"
    r"(?:com|net|org|gg|io|me|co|ru|cn|xyz|info|link|app|dev|site|online|"
    r"top|ly|tv|shop|club|biz)\b",
    re.I,
)

CODE_LASTS = timedelta(minutes=10)
MIN_REASON, MAX_REASON = 20, 500
MIN_ANSWER = 2
SAME_MISTAKES = 3
PAUSE = timedelta(minutes=15)
PRICE_DRIFT_DAYS = 7

RIGHT_AWAY = "right_away"
NEEDS_APPROVAL = "needs_approval"

# Pilots read what an assistant writes, so a link goes only to these sites
# and their subdomains.
LINK_SITES = (
    "minmatar.org",
    "zkillboard.com",
    "eveonline.com",
    "evewho.com",
    "dotlan.net",
)

# What the rules add to a change tool's own arguments.
RULE_PROPERTIES = {
    "code": {
        "type": "string",
        "description": "The one-time code from this change's preview. Leave "
        "it out to preview.",
        "maxLength": 64,
    },
    "current": {
        "type": "string",
        "description": "What is saved now, exactly as the preview says it. "
        "Needed with the code.",
        "maxLength": 4000,
    },
    "reason": {
        "type": "string",
        "description": f"Why, for a person to read: {MIN_REASON} to "
        f"{MAX_REASON} characters. Needed with the code.",
        "maxLength": 2000,
    },
    "answers": {
        "type": "string",
        "description": "Your answer to each of the preview's questions, one "
        "a line, in their order. Needed with the code.",
        "maxLength": 2000,
    },
}


@dataclass(frozen=True)
class Plan:
    """One change, worked out and not saved."""

    target: str  # what it changes, in words
    before: str
    after: str
    # Calls the website's own function. Not used with an ``ask``.
    save: Callable[[], object] | None
    now: Callable[[], str]  # what is saved, read again
    # More for the pilot to see in the preview.
    about: dict = field(default_factory=dict)
    # Text a person will read, checked before anything is saved.
    text: str = ""
    # What Undo needs beyond `before`. Kept, never shown to the assistant.
    old: dict = field(default_factory=dict)
    # A change on a settings screen, which may have to wait for approval
    # (manage_hub.assistant_requests).
    ask: Ask | None = None
    # What a save made, for the answer: a new fleet's id and page.
    made: Callable[[], dict] | None = None
    # Who decides, when it depends on what is changed: overrides the
    # action's own (one_offs.py).
    approver: str | None = None
    # Filled in by `planned()`.
    args: dict = field(default_factory=dict)


# Action.approver, when each plan names its own.
PLAN_SAYS = "@plan"
_WHO_APPROVES = {
    None: "nobody: on the site only",
    PLAN_SAYS: "the group's chiefs or the corporation's CEO and directors",
    THE_PILOT: "the pilot, on the site",
    SUPERUSERS: "superusers",
}


@dataclass(frozen=True)
class Action:
    """What one action of a tool needs. Without a mode it needs approval."""

    questions: tuple[str, ...]
    starts_as: str = NEEDS_APPROVAL
    # A key of manage_hub.assistant_actions.ACTIONS: superusers choose its
    # mode on the site.
    setting: str = ""
    # Who approves a one-off action, as manage_hub.assistant_requests names
    # them: THE_PILOT, a tribe group's code, SUPERUSERS, or what
    # `group_chiefs` and `corporation_leaders` answer. PLAN_SAYS: the plan
    # has it. None: an assistant can't ask for this one.
    approver: str | None = None

    @property
    def mode(self) -> str:
        if self.setting:
            return (
                NEEDS_APPROVAL if needs_approval(self.setting) else RIGHT_AWAY
            )
        return self.starts_as


@dataclass(frozen=True)
class ChangeTool:
    name: str
    area: str
    description: str
    properties: dict
    required: tuple[str, ...]
    # The argument that names the action.
    verb: str
    actions: dict[str, Action]
    plan: Callable[..., Plan]  # (user, args)
    # The arguments that say what is being changed: the same mistake about
    # the same thing is what pauses a tool.
    about: tuple[str, ...] = ()


def one_match(kind: str, wanted: str, options: dict) -> object:
    """The one option this text names, by its key, its name or part of it.

    `options` maps each key to (name, value)."""
    text = " ".join(str(wanted).split()).casefold()
    if not text:
        found = {}
    elif text in options:
        return options[text][1]
    else:
        found = {k: o for k, o in options.items() if o[0].casefold() == text}
        found = found or {
            k: o for k, o in options.items() if text in o[0].casefold()
        }
    if len(found) == 1:
        return next(iter(found.values()))[1]
    listed = found or options
    names = ", ".join(
        f"{name} ({key})" for key, (name, _) in list(listed.items())[:20]
    )
    more = f" and {len(listed) - 20} more" if len(listed) > 20 else ""
    raise RuleRefused(
        ONE_TARGET,
        f"“{str(wanted)[:80]}” matches {len(found) or 'no'} {kind}. "
        f"There is: {names or 'none'}{more}.",
        f"the same call with one of those as the {kind}. The part in "
        "brackets always matches only one.",
    )


def check_text(text: str, what: str) -> None:
    """Refuse text pilots shouldn't get from an assistant."""
    problem = ""
    text = unicodedata.normalize("NFKC", text)
    words = find_profanity(text)
    if words:
        problem = f"It has a word we don't post: {', '.join(words)}."
    elif re.search(r"@(everyone|here)\b|<[@#][!&]?\d+>", text, re.I):
        problem = "It would ping people."
    else:
        for link in LINKS.findall(text):
            if not _link_allowed(link):
                problem = f"It links to a site not on our list: {link[:100]}"
                break
    if problem:
        raise RuleRefused(
            CLEAN_TEXT,
            problem,
            f"the same call with that taken out of the {what}. Links may go "
            f"to {', '.join(LINK_SITES)}.",
        )


def _link_allowed(link: str) -> bool:
    if link.startswith("//"):
        link = f"https:{link}"
    elif not re.match(r"[a-z][\w+.-]*:", link, re.I):
        link = f"https://{link}"
    try:
        parts = urlsplit(link)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    return (
        parts.scheme.lower() in ("http", "https")
        and "@" not in parts.netloc
        and "\\" not in link
        and any(host == s or host.endswith(f".{s}") for s in LINK_SITES)
    )


# Running a change --------------------------------------------------------


def run(tool: ChangeTool, principal, args: dict, offered: Callable):
    """(output, error) for one call of a change tool. ``offered`` answers
    the names of the change tools this pilot may use now."""

    def answer():
        if args.get("code"):
            return _save(tool, principal, args, offered)
        return _preview(tool, principal, args)

    return guarded(tool.name, tool.about, principal.user, answer)


def guarded(name: str, about: tuple[str, ...], user, answer: Callable):
    """(output, error): a rule's no is a tool error, and the same mistake
    again and again pauses the tool."""
    paused = paused_until(name, about, user)
    if paused:
        return None, (
            f"Paused: the same mistake {SAME_MISTAKES} times. {name} "
            f"works again at {paused:%H:%M} EVE time. Nothing changed. "
            "Until then, tell the pilot what went wrong."
        )
    try:
        return answer(), None
    except RuleRefused as e:
        return None, str(e)
    except (SiteRefused, ActionRefused) as e:
        return None, str(
            RuleRefused(
                SITE,
                str(e),
                f"change what it names and call {name} again, or tell the "
                "pilot.",
            )
        )


def waits_for_approval(tool: ChangeTool, verb: str, user) -> bool:
    """Whether this change waits for a person: by its mode, because too many
    changes like it were undone, or because this pilot's assistant has to
    earn trust again (manage_hub.assistant_safety)."""
    action = tool.actions.get(verb) or Action(())
    return (
        action.mode != RIGHT_AWAY
        or one_offs.key_of(tool, verb) in stopped()
        or asks_until(user) is not None
    )


def planned(
    tool: ChangeTool, user, args: dict, waits: bool | None = None
) -> tuple[Action, Plan]:
    """The action and its change, worked out as this person. ``waits``:
    whether it waits for approval, when the caller knows."""
    verb = args[tool.verb]
    action = tool.actions.get(verb) or Action(())
    if waits is None:
        waits = waits_for_approval(tool, verb, user)
    one_off = waits and not action.setting
    # Only waits because of the safety rules: the pilot presses the button,
    # as it may be a thing only they can save.
    theirs = one_off and action.mode == RIGHT_AWAY
    if one_off and not theirs and action.approver is None:
        raise RuleRefused(
            APPROVAL,
            f"{tool.name} with {tool.verb} {verb} needs a person's approval, "
            "and an assistant can't ask for that one yet. Nothing changed.",
            "tell the pilot to do this one on the site.",
        )
    plan = tool.plan(user, args)
    if plan.before == plan.after:
        raise RuleRefused(
            NO_CHANGE,
            f"{plan.target} is already so: {plan.before}.",
            "nothing, unless the pilot wants something else.",
        )
    if plan.text:
        check_text(plan.text, "text")
    if one_off:
        approver = action.approver if plan.approver is None else plan.approver
        if theirs:
            approver = THE_PILOT
        if approver == PLAN_SAYS:
            raise ValueError(f"{tool.name} {verb}: its plan names no approver")
        plan = replace(plan, approver=approver, args=_change_args(args))
    return action, plan


def _change_args(args: dict) -> dict:
    return {k: v for k, v in args.items() if k not in RULE_PROPERTIES}


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _preview(tool: ChangeTool, principal, args: dict) -> dict:
    waits = waits_for_approval(tool, args[tool.verb], principal.user)
    action, plan = planned(tool, principal.user, args, waits)
    if waits and not plan.ask:
        one_offs.check_room(principal.user, tool, args[tool.verb], plan)
    elif waits:
        drafts.check_room(principal.user, plan.ask)
    else:
        check_left_today(principal.user)
    if plan.ask:
        would_save(principal.user, plan.ask, ask_first=waits)
    code = secrets.token_urlsafe(9)
    AgentChange.objects.create(
        user=principal.user,
        grant=principal.grant,
        area=tool.area,
        tool=tool.name,
        action=args[tool.verb],
        target=plan.target[:200],
        arguments=_change_args(args),
        before=plan.before,
        after=plan.after,
        old=plan.old,
        code_hash=_hash(code),
        expires_at=timezone.now() + CODE_LASTS,
    )
    return {
        "saved": False,
        "target": plan.target,
        "current": plan.before,
        "after": plan.after,
        **plan.about,
        **({"mode": NEEDS_APPROVAL} if waits else {}),
        **why_it_waits(principal.user, waits and action.mode == RIGHT_AWAY),
        "questions": list(action.questions),
        "code": code,
        "next": f"Nothing is saved yet. If this is what the pilot asked for, "
        f"call {tool.name} again with the same arguments plus this code, "
        "current, reason and answers. The code works once, for 10 minutes."
        + (
            ""
            if not waits
            else (
                " It then goes on the pilot's draft: nothing changes until "
                "send_request sends it and a person approves it."
                if plan.ask
                else " It then waits on the site: nothing changes until "
                "a person approves it there."
            )
        ),
    }


def _save(tool: ChangeTool, principal, args: dict, offered: Callable) -> dict:
    user = principal.user
    change = _previewed(tool, user, args)
    waits = waits_for_approval(tool, args[tool.verb], user)
    action, plan = planned(tool, user, args, waits)
    current = args.get("current", "")
    if " ".join(current.split()) != " ".join(plan.before.split()):
        raise RuleRefused(
            CURRENT_VALUE,
            f"{plan.target} is now: {plan.before}. You sent: "
            f"{current[:200] or 'nothing'}.",
            "read that, and if the change still makes sense, preview it "
            "again.",
        )
    if change.target != plan.target[:200]:
        # A name may fit someone else since: a new pilot, a new topic.
        raise RuleRefused(
            ONE_TARGET,
            f"The preview was for {change.target}. The same words now mean "
            f"{plan.target}.",
            f"preview {tool.name} again and check who or what it names.",
        )
    if (change.before, change.after) != (plan.before, plan.after):
        raise RuleRefused(
            CURRENT_VALUE,
            f"{plan.target} moved since the preview. It is now: "
            f"{plan.before}. This would make it: {plan.after}.",
            f"preview {tool.name} again.",
        )
    reason = " ".join(args.get("reason", "").split())
    if not MIN_REASON <= len(reason) <= MAX_REASON:
        raise RuleRefused(
            REASON,
            f"The reason is {len(reason)} characters. It must be "
            f"{MIN_REASON} to {MAX_REASON}.",
            "the same call with why the pilot wants this, in a sentence.",
        )
    check_text(reason, "reason")
    answers = _answers(action, args.get("answers", ""))
    check_text(args.get("answers", ""), "answers")
    if waits and not plan.ask:
        return one_offs.file(tool, change, plan, principal, reason, answers)
    if waits:
        drafts.keep(change, plan, user, reason, answers)
        return _drafted(plan, user, offered())
    _claim(change, plan, user, reason, answers)
    app = oauth.client_app_name(principal.grant.client)
    try:
        if plan.ask:
            change_settings(user, app, [plan.ask])
        else:
            with with_assistant(
                app, action=one_offs.key_of(tool, change.action)
            ):
                plan.save()
    except (SiteRefused, ActionRefused) as e:
        _finish(change, AgentChange.Status.REFUSED, error=str(e))
        raise
    except Exception:
        _finish(change, AgentChange.Status.FAILED, error="Internal error")
        raise
    now = plan.now()
    _finish(change, AgentChange.Status.SAVED, after=now)
    return {
        "saved": True,
        "target": plan.target,
        "before": plan.before,
        "now": now,
        **(plan.made() if plan.made else {}),
        "next": (
            "Tell the pilot what changed."
            if now == plan.after
            else f"The preview said {plan.after}. Tell the pilot what it is "
            "now instead."
        ),
    }


def why_it_waits(user, usually_right_away: bool) -> dict:
    """What to tell the pilot when a safety rule makes a change wait."""
    if not usually_right_away:
        return {}
    until = asks_until(user)
    if until:
        return {"why_it_waits": trust_words(until)}
    return {
        "why_it_waits": f"{UNDONE_LIMIT} changes like this were undone in a "
        "day, so each needs approval until a superuser says otherwise."
    }


def trust_words(until) -> str:
    return (
        f"{TURNED_DOWN_LIMIT} of this pilot's requests were turned down in "
        f"{TURNED_DOWN_WITHIN.days} days, so everything their assistant "
        f"changes needs approval until {until:%Y-%m-%d %H:%M} EVE time."
    )


def check_trust(user) -> None:
    """Refuse a change that can't be filed for approval, while everything
    this pilot's assistant changes needs it."""
    until = asks_until(user)
    if until:
        raise RuleRefused(
            TRUST,
            trust_words(until),
            "tell the pilot to do this one on the site.",
        )


def _drafted(plan: Plan, user, offered) -> dict:
    return {
        "saved": False,
        "drafted": True,
        "target": plan.target,
        "draft": drafts.described(drafts.in_draft(user, offered)),
        "next": "Nothing has changed on the site. When every change is on "
        "the draft, read the whole draft back to the pilot. If they agree, "
        "call send_request with the draft's code.",
    }


def _previewed(tool: ChangeTool, user, args: dict) -> AgentChange:
    """The preview this code came from, still good for this exact change."""
    change = AgentChange.objects.filter(
        user=user, tool=tool.name, code_hash=_hash(args["code"])
    ).first()
    if change is None:
        problem = "That code isn't from a preview of this tool."
    elif change.status != AgentChange.Status.PREVIEW:
        problem = "That code was used already. A code works once."
    elif change.expires_at <= timezone.now():
        problem = "That code is over 10 minutes old."
    elif change.arguments != _change_args(args):
        problem = (
            "That code is for another change: "
            f"{change.target}, {change.action}."
        )
    else:
        return change
    raise RuleRefused(
        PREVIEW_FIRST,
        problem,
        f"{tool.name} with the same arguments and no code. It answers with "
        "a new one.",
    )


def _answers(action: Action, text: str) -> list[str]:
    answers = [line.strip() for line in text.splitlines() if line.strip()]
    if len(answers) != len(action.questions) or any(
        len(answer) < MIN_ANSWER for answer in answers
    ):
        raise RuleRefused(
            CHECKLIST,
            f"There are {len(action.questions)} questions and you sent "
            f"{len(answers)} answers: {' / '.join(action.questions)}",
            "the same call with answers: one line for each question, in "
            "that order.",
        )
    return [
        f"{question} {answer}"
        for question, answer in zip(action.questions, answers)
    ]


def check_left_today(user, adding: int = 1) -> None:
    limit = AgentPilotSettings.get().changes_per_day
    day_ago = timezone.now() - timedelta(days=1)
    done = AgentChange.objects.filter(
        user=user,
        saved_at__gte=day_ago,
        status__in=(AgentChange.Status.SAVING, AgentChange.Status.SAVED),
    ).count()
    if done + adding > limit:
        raise RuleRefused(
            A_DAY,
            f"This pilot's assistants made {done} changes in 24 hours. The "
            f"most is {limit}.",
            "wait until tomorrow, or tell the pilot to do it on the site.",
        )


def _claim(
    change: AgentChange, plan: Plan, user, reason: str, answers: list[str]
):
    """Use the code up before saving, so two calls at once save one time.

    The old value was written with the preview, so it is on record whatever
    the save does."""
    with transaction.atomic():
        # Changes by one pilot take turns, so the day's limit holds.
        User.objects.select_for_update().get(pk=user.pk)
        check_left_today(user)
        now = plan.now()
        if now != plan.before:
            raise RuleRefused(
                CURRENT_VALUE,
                f"{plan.target} moved just now. It is: {now}.",
                f"preview {change.tool} again.",
            )
        claimed = AgentChange.objects.filter(
            pk=change.pk, status=AgentChange.Status.PREVIEW
        ).update(
            status=AgentChange.Status.SAVING,
            reason=reason,
            answers=answers,
            saved_at=timezone.now(),
        )
    if not claimed:
        raise RuleRefused(
            PREVIEW_FIRST,
            "That code was used already. A code works once.",
            "preview the change again.",
        )


def _finish(change: AgentChange, status: str, **fields) -> None:
    if "error" in fields:
        fields["error"] = fields["error"][:300]
    AgentChange.objects.filter(pk=change.pk).update(status=status, **fields)


# No hammering ------------------------------------------------------------


def paused_until(name: str, about: tuple[str, ...], user):
    """When this tool works again, if the pilot's assistant made the same
    mistake about the same thing three times within 15 minutes."""
    now = timezone.now()
    calls = AgentPilotCall.objects.filter(
        user=user,
        tool=name,
        created_at__gte=now - 2 * PAUSE,
        error__startswith="Refused: ",
    ).order_by("created_at", "pk")
    seen: dict[tuple, list] = {}
    until = None
    for call in calls:
        rule = call.error.split("\n", 1)[0]
        subject = tuple(str(call.arguments.get(k)) for k in about)
        times = seen.setdefault((rule, subject), [])
        times.append(call.created_at)
        if len(times) < SAME_MISTAKES:
            continue
        if times[-1] - times[-SAME_MISTAKES] <= PAUSE:
            ends = times[-1] + PAUSE
            if ends > now:
                until = max(until or ends, ends)
    return until


# What the rules are ------------------------------------------------------


def described(tools: list[ChangeTool], user) -> dict:
    """The limits and each action's mode and questions, for `get_rules`."""
    settings = AgentPilotSettings.get()
    until = asks_until(user)
    asks_first = stopped()

    def mode_of(tool: ChangeTool, verb: str) -> dict:
        action = tool.actions[verb]
        usual = action.mode
        waits = (
            usual != RIGHT_AWAY
            or until is not None
            or one_offs.key_of(tool, verb) in asks_first
        )
        return {
            "mode": NEEDS_APPROVAL if waits else RIGHT_AWAY,
            "questions": list(action.questions),
            **(
                {
                    "approved_by": _WHO_APPROVES.get(
                        THE_PILOT if usual == RIGHT_AWAY else action.approver,
                        "the group's chiefs",
                    )
                }
                if waits and not action.setting
                else {}
            ),
        }

    return {
        **({"now": trust_words(until)} if until else {}),
        "how": "Call a change tool once to preview: nothing is saved. Read "
        "the preview, then call it again with the same arguments plus code, "
        "current, reason and answers. A change that needs approval waits "
        "for a person on the site; a price goes on a draft first, and "
        "send_request sends the draft to the people who decide.",
        "limits": {
            "code_lasts_minutes": int(CODE_LASTS.total_seconds() // 60),
            "reason_characters": f"{MIN_REASON} to {MAX_REASON}",
            "changes_right_away_a_day": settings.changes_per_day,
            "price_step_percent": f"above {settings.price_step_percent} "
            "needs two pieces of evidence, above "
            f"{settings.price_step_most} is refused",
            "price_drift_percent": f"{settings.price_drift_percent} in "
            f"{PRICE_DRIFT_DAYS} days, every step added up",
            "changes_in_one_request": settings.changes_in_request,
            "requests_waiting": f"{settings.requests_waiting} for each "
            "pilot and area, and one for each item",
            "same_mistake": f"{SAME_MISTAKES} times pauses that tool for "
            f"{int(PAUSE.total_seconds() // 60)} minutes",
            "turned_down": f"{TURNED_DOWN_LIMIT} requests in "
            f"{TURNED_DOWN_WITHIN.days} days, and everything needs approval "
            f"for {ASKS_FOR.days} days",
            "undone": f"{UNDONE_LIMIT} undone changes to one action in a "
            "day, and it needs approval",
            "links_may_go_to": list(LINK_SITES),
        },
        "tools": {
            tool.name: {verb: mode_of(tool, verb) for verb in tool.actions}
            for tool in tools
        },
    }
