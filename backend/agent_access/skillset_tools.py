"""Readiness's skillsets (#3850): the name and skills of one, and the
doctrines and fits it is for.

Each saves with the website's own endpoint (`skillsets.manage`). Retiring
and deleting a skillset stay on the site.
"""

from __future__ import annotations

from fittings.models import EveDoctrine, EveFitting
from learning import manage
from learning.endpoints.skill_plans.delete_skillset_link import (
    delete_skillset_link,
)
from learning.endpoints.skill_plans.post_skillset_import_preview import (
    post_skillset_import_preview,
)
from learning.endpoints.skill_plans.post_skillset_link import (
    post_skillset_link,
)
from learning.manage_schemas import ManageSkillLine, ManageSkillsetRequest
from learning.models import SkillPlanLink
from learning.skill_plan_schemas import (
    ManageSkillImportRequest,
    ManageSkillPlanLinkRequest,
)

from . import site_calls
from .arguments import choice_of, misfit, need, text
from .models import AgentArea
from .plans import edit, given
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .trial import adding

LONGEST_SKILLS = 20_000


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


SKILLSET_ACTIONS = {
    "create": _right_away(
        "Is there no skillset for this yet?",
        "Did the pilot read the skills and levels?",
    ),
    "edit": _right_away(
        "If the skills change, is this the whole new list and not only the "
        "new ones?",
        "Which pilots who are ready now won't be after this?",
    ),
    "link": _right_away(
        "Does the skillset fit what this doctrine or fit flies?",
        "If another skillset goes, does the pilot know which one?",
    ),
    "unlink": _right_away(
        "What will pilots train for this doctrine or fit without it?"
    ),
}


def _skillsets(user) -> dict:
    return {
        str(row["id"]): (row["name"], row)
        for row in site_calls.call(user, manage.list_skillsets)
    }


def _lines(skills: list[dict]) -> list[str]:
    return [f"{skill['name']} {skill['level']}" for skill in skills]


def _skills(user, words: str) -> list[dict]:
    """The skills as the site's own import reads them."""
    # A comma never is part of a skill's name.
    read = site_calls.call(
        user,
        post_skillset_import_preview,
        payload=ManageSkillImportRequest(text=words.replace(",", "\n")),
    )
    if read["errors"]:
        first = read["errors"][0]
        raise misfit(f"skills: “{first['text']}”: {first['reason']}")
    if not read["skills"]:
        raise misfit("skills needs at least one skill and level.")
    return read["skills"]


def _form(name: str, skills: list[dict]) -> ManageSkillsetRequest:
    return ManageSkillsetRequest(
        name=name, skills=[ManageSkillLine(**skill) for skill in skills]
    )


def _plan_create(user, args: dict) -> Plan:
    name = need(args, "name", "create").strip()
    skills = _skills(user, need(args, "skills", "create"))
    if any(
        name.casefold() == other.casefold()
        for other, _ in _skillsets(user).values()
    ):
        raise misfit(f"There is a skillset named {name} already.")
    save, now, after = adding(
        lambda: site_calls.call(
            user, manage.create_skillset, payload=_form(name, skills)
        ),
        lambda made: f"{made['name']}: {', '.join(_lines(made['skills']))}",
        "no such skillset",
    )
    return Plan(
        target=f"A new skillset, {name}",
        before=now(),
        after=after,
        save=save,
        now=now,
        text=name,
    )


def _plan_edit(user, args: dict, skillset: dict) -> Plan:
    changes: dict = given(args, "name")
    if "skills" in args:
        skills = _skills(user, args["skills"])
        changes["skills"] = _lines(skills)

    def read() -> dict:
        row = _skillsets(user)[str(skillset["id"])][1]
        return {"name": row["name"], "skills": _lines(row["skills"])}

    def save():
        site_calls.call(
            user,
            manage.update_skillset,
            skillset_id=skillset["id"],
            payload=_form(
                changes.get("name", skillset["name"]),
                skills if "skills" in changes else skillset["skills"],
            ),
        )

    return edit(
        f"The skillset {skillset['name']}",
        read,
        changes,
        save,
        text=changes.get("name", ""),
    )


def _plan_link(user, args: dict, skillset: dict, verb: str) -> Plan:
    if ("doctrine" in args) == ("fitting" in args):
        raise misfit(f"{verb} needs a doctrine or a fitting, not both.")
    if verb == "link" and not skillset["active"]:
        raise misfit(f"{skillset['name']} is retired and can't be linked.")
    kind = SkillPlanLink.KIND_REQUIRED
    if "doctrine" in args:
        doctrine = one_match(
            "doctrine",
            args["doctrine"],
            {str(d.pk): (d.name, d) for d in EveDoctrine.objects.all()},
        )
        kind = args.get("kind", kind)
        slot = {"doctrine_id": doctrine.pk, "kind": kind}
        where = f"The {kind} skillset of the doctrine {doctrine.name}"
    elif "kind" in args:
        raise misfit("kind is only for a doctrine: a fit has one skillset.")
    else:
        fitting = one_match(
            "fitting",
            args["fitting"],
            {
                str(pk): (name, pk)
                for pk, name in EveFitting.objects.values_list("pk", "name")
            },
        )
        slot = {"fitting_id": fitting}
        name = EveFitting.objects.get(pk=fitting).name
        where = f"The skillset of the fit {name}"

    def linked() -> SkillPlanLink | None:
        return (
            SkillPlanLink.objects.filter(**slot).select_related("plan").first()
        )

    def now() -> str:
        link = linked()
        return link.plan.name if link else "none"

    saved = linked()
    if verb == "unlink" and (saved is None or saved.plan_id != skillset["id"]):
        raise misfit(f"{where} is {now()}, not {skillset['name']}.")

    def save():
        if verb == "link":
            site_calls.call(
                user,
                post_skillset_link,
                skillset_id=skillset["id"],
                payload=ManageSkillPlanLinkRequest(**{"kind": kind, **slot}),
            )
        else:
            site_calls.call(
                user,
                delete_skillset_link,
                skillset_id=skillset["id"],
                link_id=saved.pk,
            )

    return Plan(
        target=where,
        before=now(),
        after=skillset["name"] if verb == "link" else "none",
        save=save,
        now=now,
        old={"plan_id": saved.plan_id if saved else None},
    )


def _plan_skillset(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "create":
        return _plan_create(user, args)
    skillset = one_match(
        "skillset", need(args, "skillset", verb), _skillsets(user)
    )
    if verb == "edit":
        return _plan_edit(user, args, skillset)
    return _plan_link(user, args, skillset, verb)


SKILLSET_TOOLS = (
    ChangeTool(
        "change_skillset",
        AgentArea.SHIPS,
        "For Readiness: a skillset's name and skills, and the doctrines and "
        "fits it is for. get_settings, section skillsets, shows them. "
        "Retiring or deleting one is done on the site.",
        {
            "action": choice_of("What to do.", SKILLSET_ACTIONS),
            "skillset": text(
                "For all but create: the skillset, by name or id.", 255
            ),
            "name": text("For create and edit: its name.", 255),
            "skills": text(
                "For create and edit: every skill and level, one per line, "
                "such as Gunnery 5. It replaces the whole list.",
                LONGEST_SKILLS,
            ),
            "doctrine": text(
                "For link and unlink: the doctrine, by name or id.", 255
            ),
            "fitting": text(
                "For link and unlink: the fit, by name or id.", 255
            ),
            "kind": choice_of(
                "For a doctrine: which of its two skillsets. required when "
                "left out.",
                (
                    SkillPlanLink.KIND_REQUIRED,
                    SkillPlanLink.KIND_RECOMMENDED,
                ),
            ),
        },
        ("action",),
        "action",
        SKILLSET_ACTIONS,
        _plan_skillset,
        ("skillset", "action"),
    ),
)
