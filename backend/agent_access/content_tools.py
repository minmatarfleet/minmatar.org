"""Tools for what the site says and a few of its settings (#3850, step 6):
posts, post tags, creators' items, help topics, automatic tasks, surveys and
the message that asks pilots to add a character again.

Each saves with the website's own endpoint. The gates in ``pilot.py`` are
who may open the same screen on the site.
"""

from __future__ import annotations

from django.utils import timezone
from django.utils.text import slugify

from creators.models import CreatorItem
from creators.moderation import ModerationItemRequest, update_item
from esi_health.router import get_pilots, post_messages
from esi_health.schemas import MessageRequest
from help_tickets.settings_router import (
    HelpCategoryPatch,
    patch_category,
)
from help_tickets.settings_router import get_settings as get_help_settings
from manage_hub.assistant_actions import (
    ACTIONS,
    SUPERUSERS,
    as_saved,
    target_of,
    values_now,
)
from manage_hub.assistant_requests import Ask
from posts.models import EvePost, EveTag
from posts.router import (
    CreateEvePostRequest,
    EveTagRequest,
    UpdateEvePostRequest,
    create_post,
    create_tag,
    get_post,
    get_tag_counts,
    get_tags,
    rename_tag,
    update_post,
)
from surveys.constants import STATUS_CLOSED, STATUS_OPEN
from surveys.endpoints.manage import create_campaign, update_campaign
from surveys.endpoints.manage import list_campaigns as list_surveys
from surveys.endpoints.schemas import (
    CreateCampaignRequest,
    SpotlightQuestionInput,
    UpdateCampaignRequest,
)
from surveys.models import SurveyCampaign
from taskboard.models import TaskRuleSetting
from taskboard.rules import RULES
from tribes.helpers.publishing import KIND_POST, publishable_groups

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .plans import body_of, edit, eve_moment, eve_time, given, listed
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .setting_tools import read, show
from .site_calls import NOT_FOUND, SiteRefused

MAX_POST = 20_000
MAX_TITLE = 100
MAX_PILOTS = 50


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


def _need_id(args: dict, name: str, verb: str) -> int:
    if name not in args:
        raise misfit(f"{verb} needs {name}.")
    return args[name]


# Posts ----------------------------------------------------------------------

POST_ACTIONS = {
    "draft": _right_away(
        "Has the pilot read this text?",
        "Where do its facts come from?",
    ),
    "edit": _right_away("Has the pilot read the new text?"),
}


def _tags(user, value: str) -> dict[int, str]:
    """The tags named, by id."""
    tags = {
        str(row["tag_id"]): (row["tag"], row)
        for row in site_calls.call(user, get_tags)
    }
    rows = [one_match("tag", name, tags) for name in listed(value)]
    return {row["tag_id"]: row["tag"] for row in rows}


def _free_title(title: str, but=None) -> None:
    """The database keeps titles unique, and the address made from one
    short; the site's own form answers either with an error."""
    if len(title) > MAX_TITLE:
        raise misfit(f"A post's title is at most {MAX_TITLE} characters.")
    if EvePost.objects.filter(title__iexact=title).exclude(pk=but).exists():
        raise SiteRefused("Another post has that title.")


def _plan_draft(user, args: dict) -> Plan:
    title = need(args, "title", "draft").strip()
    _free_title(title)
    content = need(args, "content", "draft").strip()
    summary = need(args, "summary", "draft").strip()
    group = None
    if "group" in args:
        groups = {
            str(row.pk): (row.name, row)
            for row in publishable_groups(user, KIND_POST)
        }
        group = one_match("group", args["group"], groups)
    payload = CreateEvePostRequest(
        title=title,
        state="draft",
        seo_description=summary,
        content=content,
        tag_ids=list(_tags(user, args.get("tags", ""))),
        host_group_id=group.pk if group else None,
    )

    def now() -> str:
        kept = EvePost.objects.filter(user=user, title=title).exists()
        return "there" if kept else "not there"

    return Plan(
        target=f"The post “{title}”",
        before=now(),
        after="there",
        save=lambda: site_calls.call(user, create_post, payload=payload),
        now=now,
        about={
            "posted_as": group.name if group else "the alliance",
            "summary": summary,
            "content": content,
            "status": "A draft. The pilot publishes it on the site.",
        },
        text="\n".join((title, summary, content)),
    )


POST_STATUS = {
    "draft": "A draft, for the pilot and whoever may publish it.",
    "published": "Published: pilots see the change at once.",
    "trash": "In the trash. It stays there.",
}


def _plan_edit_post(user, args: dict) -> Plan:
    post_id = _need_id(args, "post_id", "edit")
    mine = EvePost.objects.filter(pk=post_id, user=user).first()
    if mine is None:
        raise SiteRefused(NOT_FOUND)
    changes = given(args, "title", "content", "summary")
    if any(not value for value in changes.values()):
        raise misfit("A post's title, summary and content can't be empty.")
    if "title" in changes:
        _free_title(changes["title"], but=post_id)
    tags = None
    if "tags" in args:
        tags = _tags(user, args["tags"])
        changes["tags"] = sorted(tags.values())
        if not changes["tags"]:
            raise misfit("Taking every tag off is done on the site.")

    def saved() -> dict:
        post = site_calls.call(user, get_post, post_id=post_id)
        return {
            **post,
            "summary": post["seo_description"],
            "tags": sorted(
                EveTag.objects.filter(pk__in=post["tag_ids"]).values_list(
                    "tag", flat=True
                )
            ),
        }

    payload = UpdateEvePostRequest(
        title=changes.get("title"),
        content=changes.get("content"),
        seo_description=changes.get("summary"),
        tag_ids=None if tags is None else list(tags),
    )
    return edit(
        f"The post “{mine.title}”",
        saved,
        changes,
        lambda: site_calls.call(
            user, update_post, post_id=post_id, payload=payload
        ),
        also=("state",),
        about={
            "status": POST_STATUS[mine.state],
            "it_will_be": changes,
        },
        text="\n".join(given(args, "title", "summary", "content").values()),
    )


def _plan_post(user, args: dict) -> Plan:
    plan = _plan_draft if args["action"] == "draft" else _plan_edit_post
    return plan(user, args)


# Post tags ------------------------------------------------------------------

TAG_ACTIONS = {
    "add": _right_away("Is there no tag like it yet?"),
    "rename": _right_away(
        "Does the new name still fit every post that has this tag?"
    ),
}


def _plan_tag(user, args: dict) -> Plan:
    name = " ".join(args["name"].split())
    if not name:
        raise misfit("name is the tag's new name.")
    payload = EveTagRequest(tag=name)
    counts = site_calls.call(user, get_tag_counts)
    if args["action"] == "add":

        def there() -> str:
            found = EveTag.objects.filter(tag__iexact=name).exists()
            return "there" if found else "not there"

        return Plan(
            target=f"The post tag {name}",
            before=there(),
            after="there",
            save=lambda: site_calls.call(user, create_tag, payload=payload),
            now=there,
            text=name,
        )
    tag = one_match(
        "tag",
        need(args, "tag", "rename"),
        {str(row["tag_id"]): (row["tag"], row) for row in counts},
    )

    def saved() -> str:
        return EveTag.objects.get(pk=tag["tag_id"]).tag

    return Plan(
        target=f"The post tag {tag['tag']}",
        before=saved(),
        after=name,
        save=lambda: site_calls.call(
            user, rename_tag, tag_id=tag["tag_id"], payload=payload
        ),
        now=saved,
        about={"posts_with_it": tag["post_count"]},
        text=name,
        old={"tag": tag["tag"]},
    )


# Creators' items ------------------------------------------------------------

ITEM_ACTIONS = {
    "feature": _right_away("Has a person watched or read it?"),
    "stop_featuring": _right_away("What takes its place, if anything?"),
    "hide": _right_away(
        "Why shouldn't pilots see it, and does its creator know?"
    ),
    "show": _right_away("Why was it hidden, and is that settled?"),
}
ITEM_CHANGES = {
    "feature": {"featured": True},
    "stop_featuring": {"featured": False},
    "hide": {"hidden": True},
    "show": {"hidden": False},
}


def _plan_item(user, args: dict) -> Plan:
    item = CreatorItem.objects.filter(pk=args["item_id"]).first()
    if item is None:
        raise SiteRefused(NOT_FOUND)
    changes = ITEM_CHANGES[args["action"]]

    def saved() -> dict:
        return CreatorItem.objects.values("hidden", "featured").get(pk=item.pk)

    return edit(
        f"{item.get_kind_display()} {item.pk} by a creator",
        saved,
        changes,
        lambda: site_calls.call(
            user,
            update_item,
            item_id=item.pk,
            payload=ModerationItemRequest(**changes),
        ),
        about={"title": {site_calls.WRITTEN: item.title}, "link": item.url},
    )


# Help topics ----------------------------------------------------------------

HELP_ACTIONS = {
    "edit": _right_away("Will a pilot know which topic to pick?"),
    "turn_on": _right_away("Who answers tickets about it?"),
    "turn_off": _right_away("Where do pilots go with this question now?"),
}


def _plan_help(user, args: dict) -> Plan:
    def topics() -> dict:
        rows = site_calls.call(user, get_help_settings)["categories"]
        return {str(row["id"]): (row["title"], row) for row in rows}

    topic = one_match("topic", args["topic"], topics())
    verb = args["action"]
    if verb == "edit":
        changes = given(args, "title", "description")
        if changes.get("title") == "":
            raise misfit("A topic needs a title.")
    else:
        changes = {"is_active": verb == "turn_on"}
    return edit(
        f"The help topic {topic['title']}",
        lambda: topics()[str(topic["id"])][1],
        changes,
        lambda: site_calls.call(
            user,
            patch_category,
            category_id=topic["id"],
            payload=HelpCategoryPatch(**changes),
        ),
        text="\n".join(given(args, "title", "description").values()),
    )


# Automatic tasks ------------------------------------------------------------

TASK_RULE = "tasks.rule"
RULE_ACTIONS = {
    "change": Action(
        (
            "How many pilots or teams have this task open now?",
            "What happens when it is ignored?",
        ),
        setting=TASK_RULE,
    )
}


def _plan_rule(user, args: dict) -> Plan:
    # pylint: disable=unused-argument
    rule = one_match(
        "automatic task",
        args["rule"],
        {code: (row.label, row) for code, row in RULES.items()},
    )
    name = args["field"]
    action = ACTIONS[TASK_RULE]
    unit = action.fields[name]
    # The site makes the row the first time it saves one; it says nothing
    # the site doesn't already do without it.
    row, _ = TaskRuleSetting.objects.get_or_create(rule=rule.code)

    def saved():
        return values_now(action, target_of(action, row.pk), [name])[name]

    asked = read(args["value"], unit, name == "enabled")
    new = as_saved(action, {name: asked})[name]
    if new is None and name == "enabled":
        raise misfit("enabled is on or off.")
    old = saved()
    return Plan(
        target=f"The automatic task {rule.label}, "
        f"{name.replace('_', ' ')}",
        before=show(old, unit),
        after=show(new, unit),
        save=None,
        now=lambda: show(saved(), unit),
        about={"what_it_does": rule.description},
        old={name: old},
        ask=Ask(TASK_RULE, row.pk, {name: new}),
    )


# Surveys --------------------------------------------------------------------

QUESTION_TYPES = ("scale5", "enps", "agree", "single", "multi", "text")
SURVEY_ACTIONS = {
    "start": Action(
        ("Is there no survey for that quarter yet?",), approver=SUPERUSERS
    ),
    "edit": Action(
        ("Do the answers already given still fit the questions?",),
        approver=SUPERUSERS,
    ),
    "open": Action(
        ("Has a person read every question?",), approver=SUPERUSERS
    ),
    "close": Action(
        ("Have pilots been told when it closes?",), approver=SUPERUSERS
    ),
}


def _questions(value: str, saved: list[dict]) -> list[dict]:
    """One a line, as `_question_line` writes it. A line that didn't change
    is the saved question as it is. Answers belong to a question's key, so a
    reworded question keeps them by keeping its key at the end of the line,
    and one with the same words has them anyway."""
    lines = {_question_line(row): row for row in saved}
    known = {row["label"]: row for row in saved}
    by_key = {row["key"]: row for row in saved}
    found = []
    for line in value.splitlines():
        line = line.strip()
        if not line:
            continue
        if line in lines:
            found.append(lines[line])
            continue
        parts = [part.strip() for part in line.split("|")]
        if not 2 <= len(parts) <= 6 or parts[0] not in QUESTION_TYPES:
            raise misfit(
                "questions is one question a line: type | question | "
                "choice; choice | required | help | key. The types are "
                f"{', '.join(QUESTION_TYPES)}."
            )
        kind, label, choices, required, more, key = parts + [""] * (
            6 - len(parts)
        )
        if key and key not in by_key:
            raise misfit(f"{key} isn't the key of a question it has.")
        before = by_key.get(key) or known.get(label, {})
        found.append(
            {
                # As the site makes one.
                "key": before.get("key")
                or slugify(label).replace("-", "_")[:40],
                "type": kind,
                "label": label,
                "help": more or before.get("help", ""),
                "choices": [
                    choice.strip()
                    for choice in choices.split(";")
                    if choice.strip()
                ],
                "required": required.casefold() == "required",
            }
        )
    return found


def _question_line(row: dict) -> str:
    return " | ".join(
        (
            row["type"],
            row["label"],
            "; ".join(row.get("choices") or []),
            "required" if row.get("required") else "",
            row.get("help") or "",
            row["key"],
        )
    )


def _question_lines(rows: list[dict]) -> list[str]:
    return [_question_line(row) for row in rows]


def _plan_new_survey(user, args: dict) -> Plan:
    year = _need_id(args, "year", "start")
    quarter = _need_id(args, "quarter", "start")
    site_calls.call(user, list_surveys)
    title = args.get("title", "").strip()
    after = f"a draft called {title}" if title else "a draft"

    def now() -> str:
        found = SurveyCampaign.objects.filter(year=year, quarter=quarter)
        return after if found.exists() else "not there"

    return Plan(
        target=f"The survey for {year} Q{quarter}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(
            user,
            create_campaign,
            payload=CreateCampaignRequest(
                year=year, quarter=quarter, title=title or None
            ),
        ),
        now=now,
        about={"title": title, "status": "A draft, until it is opened."},
        text=title,
    )


def _plan_survey(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "start":
        return _plan_new_survey(user, args)
    survey_id = _need_id(args, "survey_id", verb)

    def row() -> dict:
        rows = site_calls.call(user, list_surveys)
        found = next((r for r in rows if r["id"] == survey_id), None)
        if found is None:
            raise SiteRefused(NOT_FOUND)
        return found

    def saved() -> dict:
        survey = SurveyCampaign.objects.get(pk=survey_id)
        return {
            "title": survey.title,
            "status": survey.status,
            "opens_at": eve_time(survey.opens_at),
            "closes_at": eve_time(survey.closes_at),
            "questions": _question_lines(survey.spotlight_questions or []),
        }

    survey = row()
    changes, body, to_read = {}, {}, ""
    if verb == "edit":
        changes = body = given(args, "title")
        body = dict(changes)
        for name in ("opens_at", "closes_at"):
            if name in args:
                moment = eve_moment(args, name)
                changes[name] = eve_time(moment)
                body[name] = moment.isoformat()
        if "questions" in args:
            asked = _questions(
                args["questions"], survey["spotlight_questions"]
            )
            changes["questions"] = _question_lines(asked)
            kept = {row["key"] for row in asked}
            gone = [
                row["label"]
                for row in survey["spotlight_questions"]
                if row["key"] not in kept
            ]
            if gone:
                to_read = "Taken off, with their answers: " + "; ".join(gone)
            body["spotlight_questions"] = [
                body_of(SpotlightQuestionInput, **question)
                for question in asked
            ]
    else:
        status = STATUS_OPEN if verb == "open" else STATUS_CLOSED
        changes = body = {"status": status}
        if verb == "open":
            to_read = "\n".join(saved()["questions"])
    return edit(
        f"The survey {survey['title']}",
        saved,
        changes,
        lambda: site_calls.call(
            user,
            update_campaign,
            campaign_id=survey_id,
            payload=UpdateCampaignRequest(**body),
        ),
        in_full=True,
        more_to_read=to_read,
        about={"it_will_be": changes},
        text="\n".join(given(args, "title", "questions").values()),
    )


# The message to add a character again ---------------------------------------

MESSAGE_ACTIONS = {
    "send": Action(
        (
            "What do we need from their characters that is worth a message?",
            "Has anyone asked them already?",
        ),
        approver=SUPERUSERS,
    )
}


def _plan_message(user, args: dict) -> Plan:
    # pylint: disable=unused-argument
    rows = site_calls.call(user, get_pilots)
    pilots = {
        str(row["user_id"]): (
            row["main_character_name"] or row["username"],
            row,
        )
        for row in rows
    }
    chosen = {
        row["user_id"]: row
        for row in (
            one_match("pilot with a character to add again", name, pilots)
            for name in listed(args["pilots"])
        )
    }
    if not 1 <= len(chosen) <= MAX_PILOTS:
        raise misfit(f"pilots is 1 to {MAX_PILOTS} names, comma-separated.")
    names = {i: pilots[str(i)][0] for i in chosen}
    for user_id, row in chosen.items():
        if row["on_leave"]:
            raise SiteRefused(f"{names[user_id]} is on leave.")
        if not row["discord_linked"]:
            raise SiteRefused(f"{names[user_id]} has no Discord linked.")
        again = row["next_message_at"]
        if again and again > timezone.now():
            # The site would leave them out without a word.
            raise SiteRefused(
                f"{names[user_id]} was messaged lately, and can be again "
                f"from {eve_time(again)}."
            )
    before = {i: row["last_messaged"] for i, row in chosen.items()}
    # Whoever approves it sees who gets it.
    after = f"messaged: {', '.join(names.values())}"

    def text_of(messaged: dict) -> str:
        return "last messaged: " + ", ".join(
            f"{names[i]} {str(messaged.get(i) or 'never')[:16]}"
            for i in chosen
        )

    def now() -> str:
        rows = site_calls.call(user, get_pilots)
        last = {row["user_id"]: row["last_messaged"] for row in rows}
        if all(last.get(i) != before[i] for i in chosen):
            return after
        return text_of(last)

    return Plan(
        target=f"The message to add a character again, to {len(chosen)}",
        before=text_of(before),
        after=after,
        save=lambda: site_calls.call(
            user, post_messages, payload=MessageRequest(user_ids=list(chosen))
        ),
        now=now,
        about={
            "pilots": [
                {
                    "pilot": names[i],
                    "characters": row["characters"],
                    "last_messaged": row["last_messaged"],
                }
                for i, row in chosen.items()
            ],
            "tells": "Each gets one Discord message. The site leaves out "
            "anyone messaged in the last week.",
        },
    )


CONTENT_TOOLS = (
    ChangeTool(
        "write_site_post",
        AgentArea.CONTENT,
        "Write a post for the site as a draft, or edit one the pilot wrote. "
        "It never publishes: the pilot does that on the site.",
        {
            "action": choice_of("What to do.", POST_ACTIONS),
            "post_id": whole_id("For edit: the pilot's own post."),
            "title": text("The title.", MAX_TITLE),
            "summary": text("One or two sentences for lists and links.", 300),
            "content": text("The post, in Markdown.", MAX_POST),
            "tags": text("Tags by name, comma-separated.", 500),
            "group": text(
                "For draft: post as this tribe group. Left out: as the "
                "alliance."
            ),
        },
        ("action",),
        "action",
        POST_ACTIONS,
        _plan_post,
        ("post_id", "title"),
    ),
    ChangeTool(
        "change_post_tag",
        AgentArea.CONTENT,
        "Add a tag for posts, or rename one. Merging and deleting stay on "
        "the site.",
        {
            "action": choice_of("What to do.", TAG_ACTIONS),
            "tag": text("For rename: the tag as it is now."),
            "name": text("The new name.", 100),
        },
        ("action", "name"),
        "action",
        TAG_ACTIONS,
        _plan_tag,
        ("tag", "name"),
    ),
    ChangeTool(
        "change_creator_item",
        AgentArea.CONTENT,
        "Feature or hide one video, stream or article by our creators. "
        "get_settings, section creator_items, lists them.",
        {
            "action": choice_of("What to do.", ITEM_ACTIONS),
            "item_id": whole_id("The item, from get_settings."),
        },
        ("action", "item_id"),
        "action",
        ITEM_ACTIONS,
        _plan_item,
        ("item_id",),
    ),
    ChangeTool(
        "change_help_category",
        AgentArea.CONTENT,
        "A topic pilots pick when they open a help ticket: its name, its "
        "description, or whether it is on.",
        {
            "action": choice_of("What to do.", HELP_ACTIONS),
            "topic": text("The topic as it is now."),
            "title": text("For edit: a new name.", 100),
            "description": text("For edit: a new description.", 2000),
        },
        ("action", "topic"),
        "action",
        HELP_ACTIONS,
        _plan_help,
        ("topic",),
    ),
    ChangeTool(
        "change_task_rule",
        AgentArea.CONTENT,
        "Ask for a change to one automatic task: on or off, or its days. "
        "Superusers approve it.",
        {
            "action": choice_of("What to do.", RULE_ACTIONS),
            "rule": text("The automatic task, by name."),
            "field": choice_of("What changes.", ACTIONS[TASK_RULE].fields),
            "value": text(
                "on or off, a number of days, or none for the usual days.", 20
            ),
        },
        ("action", "rule", "field", "value"),
        "action",
        RULE_ACTIONS,
        _plan_rule,
        ("rule", "field"),
    ),
    ChangeTool(
        "change_survey",
        AgentArea.CONTENT,
        "For survey managers: start a quarter's survey, change its title, "
        "dates or extra questions, or open or close it. Superusers approve "
        "it.",
        {
            "action": choice_of("What to do.", SURVEY_ACTIONS),
            "survey_id": whole_id("The survey, from get_survey_results."),
            "year": {
                "type": "integer",
                "description": "For start.",
                "minimum": 2024,
                "maximum": 2100,
            },
            "quarter": {
                "type": "integer",
                "description": "For start.",
                "minimum": 1,
                "maximum": 4,
            },
            "title": text("Its title.", 128),
            "opens_at": text("For edit: EVE time, 2027-01-05 20:00.", 40),
            "closes_at": text("For edit: EVE time, 2027-01-05 20:00.", 40),
            "questions": text(
                "For edit: every extra question, one a line: type | question "
                "| choice; choice | required | help | key. One left out is "
                "taken off. The key keeps a reworded question's answers. "
                f"Types: {', '.join(QUESTION_TYPES)}.",
                8000,
            ),
        },
        ("action",),
        "action",
        SURVEY_ACTIONS,
        _plan_survey,
        ("survey_id",),
    ),
    ChangeTool(
        "message_pilots_to_reconnect",
        AgentArea.CONTENT,
        "Ask pilots on Discord to add a character again, because its EVE "
        "sign-in broke. Superusers approve it.",
        {
            "action": choice_of("What to do.", MESSAGE_ACTIONS),
            "pilots": text(
                "Pilots by name or user_id, comma-separated, from "
                "get_settings, section esi_pilots.",
                2000,
            ),
        },
        ("action", "pilots"),
        "action",
        MESSAGE_ACTIONS,
        _plan_message,
        ("pilots",),
    ),
)
