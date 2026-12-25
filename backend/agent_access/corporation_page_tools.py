"""A corporation's page and settings, for assistants (#3850, step 4): its
words, what it asks of applicants, its Reddit post and a fresh read of EVE.

Each saves with the website's own endpoint, for its CEO and directors.
"""

from __future__ import annotations

from applications.models import CorporationRequirement as Rule
from applications.requirements import rules as requirement_rules
from applications.requirements.services import (
    MAX_TOPICS,
    corporation_rules,
    interview_topics,
)
from applications.requirements_router import (
    InterviewTopicsRequest,
    RequirementCreateRequest,
    RequirementUpdateRequest,
    create_corporation_requirement,
    put_corporation_interview_topics,
    update_corporation_requirement,
)
from eveonline.endpoints.corporations.post_corporation_refresh import (
    post_corporation_refresh,
)
from eveonline.endpoints.corporations.put_corporation_activity_focus import (
    put_corporation_activity_focus,
)
from eveonline.endpoints.corporations.put_corporation_page_text import (
    put_corporation_page_text,
)
from eveonline.endpoints.corporations.schemas import (
    CorporationActivityFocusUpdate,
    CorporationPageTextUpdate,
)
from eveonline.helpers.corporations.page_text import (
    INTRODUCTION_MAX,
    NEW_PILOTS_LINE_MAX,
    TAGLINE_MAX,
    TEXT_MAX,
    page_text,
)
from eveonline.helpers.corporations.permissions import (
    can_edit_corporation_settings,
)
from eveonline.models import EveCorporation
from eveonline.tasks.corporations import refresh_corporation_on_request
from recruitment.forum_posts import forum_post_settings
from recruitment.router import put_corporation_forum_post
from recruitment.schemas import CorporationForumPostUpdate
from reddit.approval import normalize_text, pending_change
from reddit.corporation_posts import CONTENT_MAX, TITLE_MAX
from reddit.models import RedditPostTemplate
from reddit.router import put_corporation_post
from reddit.schemas import CorporationRedditPostUpdate

from . import site_calls
from .arguments import choice_of, misfit, need, text, told_apart, whole_id
from .corporation_people_tools import CORPORATION_ID, named_corporation
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import WRITTEN


def _edited(user, args: dict) -> EveCorporation:
    """The corporation, if this pilot may change its settings."""
    corporation = named_corporation(args)
    if not can_edit_corporation_settings(user, corporation):
        raise misfit("The pilot isn't that corporation's CEO or a director.")
    return corporation


def _again(corporation: EveCorporation) -> EveCorporation:
    return EveCorporation.objects.get(pk=corporation.pk)


# refresh_corporation -----------------------------------------------------

REFRESH = {
    "refresh": Action(
        ("Is what the site shows for this corporation out of date?",),
        RIGHT_AWAY,
    )
}


def _plan_refresh(user, args: dict) -> Plan:
    corporation = _edited(user, args)
    if refresh_corporation_on_request.cooling_down(corporation.corporation_id):
        raise misfit(
            f"{corporation.name} was read from EVE just now. Try again in a "
            "few minutes."
        )

    def now() -> str:
        when = _again(corporation).esi_refreshed_at
        return f"last read {when:%Y-%m-%d %H:%M} EVE time" if when else "never"

    return Plan(
        target=f"{corporation.name} as EVE has it",
        before=now(),
        after="being read again, which takes a few minutes",
        save=lambda: site_calls.call(
            user,
            post_corporation_refresh,
            corporation_id=corporation.corporation_id,
        ),
        now=now,
    )


# change_corporation_page -------------------------------------------------

_WORDS = Action(
    (
        "Did the CEO or director agree to these exact words?",
        "Is anything of the old text lost that should stay?",
    ),
    RIGHT_AWAY,
)
# Action: (the site's field, its longest text).
_TEXTS = {
    "headline": ("introduction", INTRODUCTION_MAX),
    "tagline": ("tagline", TAGLINE_MAX),
    "new_pilots_line": ("new_pilots_line", NEW_PILOTS_LINE_MAX),
    "about": ("biography", TEXT_MAX),
    "highlights": ("highlights", TEXT_MAX),
    "how_we_fly": ("activity_summary", TEXT_MAX),
}
PAGE = {
    **{name: _WORDS for name in _TEXTS},
    "forum_link": Action(
        ("Is this the corporation's own recruitment thread?",), RIGHT_AWAY
    ),
    "members_count": Action(
        ("Did the CEO or director choose what Members measures?",), RIGHT_AWAY
    ),
}


def _plan_page(user, args: dict) -> Plan:
    corporation = _edited(user, args)
    verb, value = args["action"], args["value"].strip()
    ids = {"corporation_id": corporation.corporation_id}
    if verb == "members_count":
        focus = dict(EveCorporation.ActivityFocus.choices)
        chosen = one_match(
            "choice", value, {key: (name, key) for key, name in focus.items()}
        )
        return Plan(
            target=f"What Members counts for {corporation.name}",
            before=focus[corporation.activity_focus],
            after=focus[chosen],
            save=lambda: site_calls.call(
                user,
                put_corporation_activity_focus,
                payload=CorporationActivityFocusUpdate(activity_focus=chosen),
                **ids,
            ),
            now=lambda: focus[_again(corporation).activity_focus],
            old={"activity_focus": corporation.activity_focus},
        )
    if verb == "forum_link":
        if not value:
            raise misfit("Taking the link away is done on the site.")

        def link() -> str:
            return forum_post_settings(corporation)["url"] or "none"

        return Plan(
            target=f"The EVE forums thread of {corporation.name}",
            before=link(),
            after=value,
            save=lambda: site_calls.call(
                user,
                put_corporation_forum_post,
                payload=CorporationForumPostUpdate(url=value),
                **ids,
            ),
            now=link,
            text=value,
            old={"url": link()},
        )
    field, longest = _TEXTS[verb]
    if len(value) > longest:
        raise misfit(f"Keep {verb} under {longest} characters.")
    old = page_text(corporation)[field] or ""
    return Plan(
        target=f"{verb.replace('_', ' ').capitalize()} of {corporation.name}",
        before=told_apart(old),
        after=told_apart(value),
        save=lambda: site_calls.call(
            user,
            put_corporation_page_text,
            payload=CorporationPageTextUpdate(**{field: value}),
            **ids,
        ),
        now=lambda: told_apart(page_text(_again(corporation))[field] or ""),
        about={"text_now": {WRITTEN: old}, "new_text": value},
        text=value,
        old={field: old},
    )


# change_corporation_requirement ------------------------------------------

REQUIREMENT = {
    "add": Action(
        (
            "Did the CEO or director ask for this rule?",
            "Should it stop pilots from applying (required), or only show "
            "(preferred)?",
        ),
        RIGHT_AWAY,
    ),
    "edit": Action(
        ("Did the CEO or director name this rule and the change?",), RIGHT_AWAY
    ),
    "topics": Action(
        (
            "Did the CEO or director agree to the whole list?",
            "Is a topic of the old list lost that should stay?",
        ),
        RIGHT_AWAY,
    ),
}
_KINDS = dict(Rule.KIND_CHOICES)
_WHO = dict(Rule.WHO_CHOICES)
_IMPORTANCE = dict(Rule.IMPORTANCE_CHOICES)


def _rule_params(args: dict) -> dict:
    """The rule's own values this call names, as the site keeps them."""
    params = {
        name: args[name]
        for name in ("months", "active_months", "level")
        if name in args
    }
    if "skill_points" in args:
        params["minimum"] = args["skill_points"]
    if args.get("timezones"):
        codes = [c.strip().upper() for c in args["timezones"].split(",")]
        known = requirement_rules.rule_options()["brackets"]
        wrong = [code for code in codes if code not in known]
        if wrong:
            raise misfit(f"timezones are some of {', '.join(known)}.")
        params["brackets"] = codes
    if args.get("doctrine") and args.get("role"):
        raise misfit("Name a doctrine or a role, not both.")
    if args.get("doctrine"):
        options = requirement_rules.rule_options()["doctrines"]
        params["target"] = requirement_rules.TARGET_DOCTRINE
        params["doctrine_id"] = one_match(
            "doctrine",
            args["doctrine"],
            {str(d["id"]): (d["name"], d["id"]) for d in options},
        )
    if args.get("role"):
        options = requirement_rules.rule_options()["capabilities"]
        params["target"] = requirement_rules.TARGET_CAPABILITY
        params["capability"] = one_match(
            "role",
            args["role"],
            {c["key"].casefold(): (c["label"], c["key"]) for c in options},
        )
    return params


def _rule_words(rule) -> str:
    names = requirement_rules.doctrine_names_for([rule])
    said = requirement_rules.describe(rule, names)
    return f"{said} ({_IMPORTANCE[rule.importance].lower()})"


def _plan_requirement(user, args: dict) -> Plan:
    corporation = _edited(user, args)
    if args["action"] == "topics":
        return _plan_topics(user, args, corporation)
    ids = {"corporation_id": corporation.corporation_id}
    saved = {rule.pk: rule for rule in corporation_rules(corporation)}
    rule = None
    if args["action"] == "edit":
        rule = saved.get(args.get("requirement_id"))
        if rule is None:
            listed = "; ".join(
                f"{pk}: {_rule_words(row)}" for pk, row in saved.items()
            )
            raise misfit(
                f"edit needs the requirement_id of one of these: "
                f"{listed or 'there are none'}."
            )
        if args.get("kind", rule.kind) != rule.kind:
            raise misfit("A requirement keeps its kind: add another instead.")
    elif len(saved) >= requirement_rules.MAX_RULES_PER_CORPORATION:
        raise misfit(
            f"{corporation.name} has {len(saved)} requirements, the most a "
            "corporation can have."
        )
    kind = rule.kind if rule else need(args, "kind", "add")
    given = _rule_params(args)
    kept = rule.params if rule and "target" not in given else {}
    if rule and "target" in given and "level" not in given:
        given["level"] = (rule.params or {}).get("level")
    try:
        clean = requirement_rules.clean_rule(
            kind,
            {**(kept or {}), **given},
            args.get("who", rule.who if rule else Rule.WHO_ANY),
            args.get(
                "importance",
                rule.importance if rule else Rule.IMPORTANCE_PREFERRED,
            ),
        )
    except requirement_rules.RuleError as error:
        raise misfit(f"{error}.") from None
    values = {
        "params": clean.params,
        "who": clean.who,
        "importance": clean.importance,
    }

    def now() -> str:
        found = [
            row
            for row in corporation_rules(corporation)
            if (row.pk == rule.pk if rule else row.pk not in saved)
        ]
        return _rule_words(found[0]) if found else "no such requirement"

    def save():
        if rule is None:
            return site_calls.call(
                user,
                create_corporation_requirement,
                payload=RequirementCreateRequest(kind=kind, **values),
                **ids,
            )
        return site_calls.call(
            user,
            update_corporation_requirement,
            requirement_id=rule.pk,
            payload=RequirementUpdateRequest(**values),
            **ids,
        )

    return Plan(
        target=(
            f"Requirement {rule.pk} of {corporation.name}"
            if rule
            else f"A new requirement of {corporation.name}"
        ),
        before=now(),
        after=_rule_words(clean),
        save=save,
        now=now,
        old=(
            {
                "params": rule.params,
                "who": rule.who,
                "importance": rule.importance,
            }
            if rule
            else {}
        ),
    )


def _plan_topics(user, args: dict, corporation: EveCorporation) -> Plan:
    topics = [
        " ".join(line.lstrip("-*• ").split())
        for line in need(args, "topics", "topics").splitlines()
    ]
    topics = list(dict.fromkeys(topic for topic in topics if topic))
    if not 1 <= len(topics) <= MAX_TOPICS:
        raise misfit(f"Give 1 to {MAX_TOPICS} topics, one on each line.")
    old = interview_topics(corporation)

    def words(rows: list[str]) -> str:
        return f"{len(rows)} topics, {told_apart(chr(10).join(rows))}"

    return Plan(
        target=f"Interview topics of {corporation.name}",
        before=words(old),
        after=words(topics),
        save=lambda: site_calls.call(
            user,
            put_corporation_interview_topics,
            corporation_id=corporation.corporation_id,
            payload=InterviewTopicsRequest(topics=topics),
        ),
        now=lambda: words(interview_topics(_again(corporation))),
        about={"topics_now": {WRITTEN: old}, "new_topics": topics},
        text="\n".join(topics),
        old={"topics": old},
    )


# change_corporation_reddit_post ------------------------------------------

# The site itself holds the new words for a superuser (reddit.approval), so
# the tool saves them there and they wait in the one place superusers look.
REDDIT = {
    "change_words": Action(
        (
            "Did the CEO or director agree to the title and the text?",
            "Do they know a superuser reads it before it goes on Reddit?",
        ),
        RIGHT_AWAY,
    )
}


def _reddit_words(corporation: EveCorporation) -> tuple[str, str, str]:
    """(title, text, what happens to them) as they are now."""
    template = RedditPostTemplate.objects.filter(
        corporation=corporation
    ).first()
    if template is None:
        return "", "", "no post"
    change = pending_change(template)
    if change:
        return change.title, change.content, "waits for a superuser"
    state = "approved" if template.approved else "not approved"
    return template.title, template.content, state


def _plan_reddit(user, args: dict) -> Plan:
    corporation = _edited(user, args)
    template = RedditPostTemplate.objects.filter(
        corporation=corporation
    ).first()
    method = (
        template.delivery_method if template else RedditPostTemplate.ALLIANCE
    )
    if method not in RedditPostTemplate.AUTOMATIC_METHODS:
        raise misfit(
            f"{corporation.name} posts by hand, so no superuser would read "
            "new words first. Those are changed on the site."
        )
    title = " ".join(args["title"].split())
    content = normalize_text(args["text"].strip())
    old_title, old_content, _ = _reddit_words(corporation)

    def words(new_title, new_content, state) -> str:
        if not new_title and not new_content:
            return state
        said = told_apart(f"{new_title}\n{new_content}")
        return f"{said}, {state}"

    return Plan(
        target=f"The Reddit post of {corporation.name}",
        before=words(*_reddit_words(corporation)),
        after=words(title, content, "waits for a superuser"),
        save=lambda: site_calls.call(
            user,
            put_corporation_post,
            corporation_id=corporation.corporation_id,
            payload=CorporationRedditPostUpdate(
                title=title, content=content, delivery_method=method
            ),
        ),
        now=lambda: words(*_reddit_words(corporation)),
        about={
            "title_now": {WRITTEN: old_title},
            "text_now": {WRITTEN: old_content},
            "new_title": title,
            "new_text": content,
        },
        text=f"{title}\n{content}",
        old={"title": old_title, "content": old_content},
    )


def _number(description: str, low: int, high: int) -> dict:
    return {
        "type": "integer",
        "description": description,
        "minimum": low,
        "maximum": high,
    }


PAGE_TOOLS = (
    ChangeTool(
        "refresh_corporation",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: read the corporation from EVE again.",
        {
            "corporation_id": CORPORATION_ID,
            "action": choice_of("What to do.", REFRESH),
        },
        ("corporation_id", "action"),
        "action",
        REFRESH,
        _plan_refresh,
        ("corporation_id",),
    ),
    ChangeTool(
        "change_corporation_page",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: the words on the corporation's page, its "
        "EVE forums thread, and what its Members tab counts.",
        {
            "corporation_id": CORPORATION_ID,
            "action": choice_of("What to change.", PAGE),
            "value": text(
                "The whole new text (Markdown in about, highlights and "
                "how_we_fly), the thread's address, or for members_count "
                f"{', '.join(EveCorporation.ActivityFocus.values)}.",
                TEXT_MAX,
            ),
        },
        ("corporation_id", "action", "value"),
        "action",
        PAGE,
        _plan_page,
        ("corporation_id", "action"),
    ),
    ChangeTool(
        "change_corporation_requirement",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: add or edit a requirement for "
        "applicants, or set what recruiters ask about. Removing a "
        "requirement is done on the site.",
        {
            "corporation_id": CORPORATION_ID,
            "action": choice_of("What to do.", REQUIREMENT),
            "requirement_id": whole_id(
                "For edit: from get_corporation, section requirements."
            ),
            "kind": choice_of("For add: what it asks for.", _KINDS),
            "importance": choice_of(
                "required stops pilots from applying; preferred only shows.",
                _IMPORTANCE,
            ),
            "who": choice_of("Which character must meet it.", _WHO),
            "doctrine": text("For ships: a doctrine's name.", 200),
            "role": text("For ships: a role instead of a doctrine.", 100),
            "level": choice_of(
                "For ships: how ready the pilot must be.",
                requirement_rules.SHIP_LEVELS,
            ),
            "months": _number(
                "For kills, the last 1 to 12 months; for character_age, the "
                "age in months.",
                1,
                240,
            ),
            "active_months": _number(
                "For kills: in how many of those months.", 1, 12
            ),
            "skill_points": _number(
                "For skill_points: at least this many.", 1, 10**9
            ),
            "timezones": text(
                "For prime_time: such as US, EU, separated by commas.", 100
            ),
            "topics": text(
                "For topics: the whole list, one topic on each line.", 3000
            ),
        },
        ("corporation_id", "action"),
        "action",
        REQUIREMENT,
        _plan_requirement,
        ("corporation_id", "action", "requirement_id"),
    ),
    ChangeTool(
        "change_corporation_reddit_post",
        AgentArea.CORPORATIONS,
        "For its CEO and directors: new words for the corporation's Reddit "
        "post. A superuser approves them on the site before they are posted.",
        {
            "corporation_id": CORPORATION_ID,
            "action": choice_of("What to do.", REDDIT),
            "title": text("The post's whole title.", TITLE_MAX),
            "text": text("The post's whole text, in Markdown.", CONTENT_MAX),
        },
        ("corporation_id", "action", "title", "text"),
        "action",
        REDDIT,
        _plan_reddit,
        ("corporation_id",),
    ),
)
