"""Tools for people who lead a team (#3850, step 6): give a task, remind
someone, and run a project. The website's own endpoints say who may.
"""

from __future__ import annotations

from manage_hub.assistant_requests import THE_PILOT
from taskboard.endpoints.get_assignees import get_assignees
from taskboard.endpoints.get_project import get_project
from taskboard.endpoints.get_team_rule import get_team_rule
from taskboard.endpoints.get_templates import get_templates
from taskboard.endpoints.post_project import post_project
from taskboard.endpoints.post_project_finish import post_project_finish
from taskboard.endpoints.post_project_update import post_project_update
from taskboard.endpoints.post_task import post_task
from taskboard.endpoints.post_team_rule_remind import post_team_rule_remind
from taskboard.models import Project, ProjectUpdate, Task
from taskboard.rules import RULES
from taskboard.schemas import (
    ProjectCreateRequest,
    ProjectUpdateRequest,
    TaskCreateRequest,
)

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .models import AgentArea
from .plans import a_date, body_of
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import NOT_FOUND, SiteRefused

GIVE_ACTIONS = {
    "give": Action(
        (
            "Is it one thing, with a clear end?",
            "Does this person or team know why it is theirs?",
        ),
        approver=THE_PILOT,
    ),
    "remind": Action(
        ("Have you checked it isn't done already?",),
        approver=THE_PILOT,
    ),
}


def _project_named(user, args: dict) -> str:
    """The project and stage a task goes in, by name."""
    if "project_id" not in args:
        if "stage_id" in args:
            raise misfit("stage_id goes with project_id.")
        return ""
    project = site_calls.call(user, get_project, project_id=args["project_id"])
    where = f"in the project “{project['name']}”"
    if "stage_id" not in args:
        return where
    stages = {row["id"]: row["name"] for row in project["stages"]}
    if args["stage_id"] not in stages:
        raise misfit(
            "stage_id is one of this project's: "
            + ", ".join(f"{i} ({name})" for i, name in stages.items())
        )
    return f"{where}, stage {stages[args['stage_id']]}"


def _plan_give(user, args: dict) -> Plan:
    title = need(args, "title", "give").strip()
    wanted = need(args, "to", "give").strip()
    found = site_calls.call(user, get_assignees, q=wanted)
    options = {
        **{
            str(person["user_id"]): (person["name"], ("pilot", person))
            for person in found["people"]
        },
        **{
            team["screen"]: (team["label"], ("team", team))
            for team in found["teams"]
        },
    }
    kind, who = one_match("pilot or team you lead", wanted, options)
    due = a_date(args, "due_date")
    body = args.get("details", "").strip()
    link = args.get("link", "").strip()
    mine = (
        {"user_id": who["user_id"]}
        if kind == "pilot"
        else {
            "team_role": who["screen"],
            "user_id": None,
        }
    )
    usual = Task.WHEN_DATE if due else Task.WHEN_THIS_WEEK
    soon = args.get("when", usual)
    if (soon == Task.WHEN_DATE) != bool(due):
        raise misfit(f"due_date goes with when {Task.WHEN_DATE}, and only it.")
    where = _project_named(user, args)
    payload = body_of(
        TaskCreateRequest,
        title=title,
        assignee_id=who["user_id"] if kind == "pilot" else None,
        screen=who["screen"] if kind == "team" else "",
        when=soon,
        due_date=due,
        body=body,
        link_url=link,
        project_id=args.get("project_id"),
        stage_id=args.get("stage_id"),
    )

    when = dict(Task.WHEN_CHOICES).get(payload.when, payload.when)
    # All of it: the pilot approves it from this on the site.
    after = "\n".join(
        part
        for part in (
            f"given, {due.isoformat() if due else when}",
            body,
            link,
            where,
        )
        if part
    )

    def now() -> str:
        given = Task.objects.filter(
            created_by=user,
            title=title,
            status=Task.STATUS_OPEN,
            **mine,
        ).exists()
        return after if given else "not given"

    name = who["name"] if kind == "pilot" else who["label"]
    return Plan(
        target=f"The task “{title}” for {name}",
        before=now(),
        after=after,
        save=lambda: site_calls.call(user, post_task, payload=payload),
        now=now,
        about={
            "when": when,
            "due": due.isoformat() if due else None,
            "details": body,
            "link": link,
            **(
                {"open_tasks_they_have": who.get("open_tasks", 0)}
                if kind == "pilot"
                else {}
            ),
        },
        text="\n".join((title, body, link)),
    )


def _plan_remind(user, args: dict) -> Plan:
    for name in ("team_id", "task_id"):
        if name not in args:
            raise misfit(f"remind needs {name}.")
    where = {
        "kind": need(args, "team_kind", "remind"),
        "team_id": args["team_id"],
        "rule": need(args, "rule", "remind").strip(),
    }

    def row() -> dict:
        rows = site_calls.call(user, get_team_rule, **where)
        found = next(
            (r for r in rows if r["task_id"] == args["task_id"]), None
        )
        if found is None:
            raise SiteRefused(NOT_FOUND)
        return found

    def now() -> str:
        return "reminded" if row()["reminded_at"] else "not reminded"

    saved = row()
    if saved["reminders_off"]:
        raise SiteRefused("They haven't turned on reminders.")
    if not saved["reminded_at"] and not saved["can_remind"]:
        raise SiteRefused("This one can't be reminded yet.")
    rule = RULES.get(where["rule"])
    label = rule.label if rule else "a task"
    pilot = (saved["pilot"] or {}).get("name", "a pilot")
    return Plan(
        target=f"A reminder to {pilot}: {label} (task {args['task_id']})",
        before=now(),
        after="reminded",
        save=lambda: site_calls.call(
            user, post_team_rule_remind, task_id=args["task_id"], **where
        ),
        now=now,
        about={
            "task": saved["detail"],
            "tells": "They get one Discord message. It can't be sent twice.",
        },
    )


def _plan_give_task(user, args: dict) -> Plan:
    plan = _plan_give if args["action"] == "give" else _plan_remind
    return plan(user, args)


PROJECT_ACTIONS = {
    "start": Action(
        (
            "Is there no open project for this already?",
            "Has the pilot said they will lead it?",
        ),
        RIGHT_AWAY,
    ),
    "update": Action(
        ("What changed since the last update?",),
        RIGHT_AWAY,
    ),
    "finish": Action(
        (
            "Does the pilot know its open tasks close too, and that it "
            "can't be opened again?",
        ),
        RIGHT_AWAY,
    ),
}


def _plan_start(user, args: dict) -> Plan:
    name = need(args, "name", "start").strip()
    template = None
    if "template" in args:
        template = one_match(
            "template",
            args["template"],
            {
                str(row["id"]): (row["name"], row)
                for row in site_calls.call(user, get_templates)
            },
        )
    starts_on = a_date(args, "starts_on")
    target_date = a_date(args, "target_date")
    link = args.get("link", "").strip()
    payload = body_of(
        ProjectCreateRequest,
        name=name,
        template_id=template["id"] if template else None,
        starts_on=starts_on,
        target_date=target_date,
        link_url=link,
    )

    def now() -> str:
        started = Project.objects.filter(
            lead=user, name=name, status=Project.STATUS_OPEN
        ).exists()
        return "started" if started else "not started"

    return Plan(
        target=f"The project “{name}”",
        before=now(),
        after="started",
        save=lambda: site_calls.call(user, post_project, payload=payload),
        now=now,
        about={
            "lead": "The pilot. Someone else as lead is set on the site.",
            "template": template["name"] if template else "none",
            "tasks_it_opens": template["task_count"] if template else 0,
            "starts_on": args.get("starts_on") or "today",
            "target_date": args.get("target_date") or "none",
        },
        text=f"{name}\n{link}",
    )


def _latest_update(project_id: int) -> str:
    updates = ProjectUpdate.objects.filter(project_id=project_id)
    latest = updates.order_by("-pk").first()
    if latest is None:
        return "no updates"
    return f"{latest.get_health_display()}, {updates.count()} updates"


def _plan_project(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "start":
        return _plan_start(user, args)
    if "project_id" not in args:
        raise misfit(f"{verb} needs project_id, from get_my_tasks.")
    project_id = args["project_id"]
    project = site_calls.call(user, get_project, project_id=project_id)
    target = f"The project “{project['name']}”"
    if not project["can_edit"]:
        raise SiteRefused("Only the project's lead does that.")
    if project["status"] == Project.STATUS_FINISHED and verb == "update":
        raise SiteRefused("That project is finished.")
    if verb == "finish":
        open_tasks = Task.objects.filter(
            project_id=project_id, status=Task.STATUS_OPEN
        )

        def status() -> str:
            now = Project.objects.get(pk=project_id).get_status_display()
            return f"{now}, {open_tasks.count()} open tasks"

        return Plan(
            target=target,
            before=status(),
            after=f"{dict(Project.STATUS_CHOICES)[Project.STATUS_FINISHED]}, "
            "0 open tasks",
            save=lambda: site_calls.call(
                user, post_project_finish, project_id=project_id
            ),
            now=status,
            about={
                "undo": "None on the site: a finished project and the tasks "
                "it closed don't open again."
            },
            old={
                "status": project["status"],
                "open_tasks": list(open_tasks.values_list("pk", flat=True)),
            },
        )
    health = need(args, "health", "update")
    body = need(args, "details", "update").strip()
    count = ProjectUpdate.objects.filter(project_id=project_id).count()
    label = dict(ProjectUpdate.HEALTH_CHOICES)[health]
    return Plan(
        target=target,
        before=_latest_update(project_id),
        after=f"{label}, {count + 1} updates",
        save=lambda: site_calls.call(
            user,
            post_project_update,
            project_id=project_id,
            payload=ProjectUpdateRequest(health=health, body=body),
        ),
        now=lambda: _latest_update(project_id),
        about={"update": body},
        text=body,
    )


DATE = "a date, such as 2027-01-05."
TASK_TOOLS = (
    ChangeTool(
        "give_task",
        AgentArea.TASKS,
        "For leaders: give a pilot or a team you lead one task, or remind "
        "one pilot about an automatic task. The pilot you act for approves "
        "it on the site.",
        {
            "action": choice_of("What to do.", GIVE_ACTIONS),
            "to": text("For give: the pilot, or the team, by name."),
            "title": text("For give: what needs doing, in a few words."),
            "details": text("For give: the rest of it.", 4000),
            "when": choice_of(
                "For give: how soon. Left out: this week, or the due_date.",
                dict(Task.WHEN_CHOICES),
            ),
            "due_date": text(f"For give, with when date: {DATE}", 10),
            "link": text("For give: a link to the thing itself.", 500),
            "project_id": whole_id("For give: put it in this project."),
            "stage_id": whole_id("For give: the project's stage."),
            "team_kind": choice_of(
                "For remind, from list_team_tasks.",
                ("corporation", "tribe", "tribe_group"),
            ),
            "team_id": whole_id("For remind, from list_team_tasks."),
            "rule": text("For remind, from list_team_tasks.", 64),
            "task_id": whole_id("For remind, from list_team_tasks."),
        },
        ("action",),
        "action",
        GIVE_ACTIONS,
        _plan_give_task,
        ("to", "title", "task_id"),
    ),
    ChangeTool(
        "run_project",
        AgentArea.TASKS,
        "For leaders: start a project, post an update on one you lead, or "
        "finish it.",
        {
            "action": choice_of("What to do.", PROJECT_ACTIONS),
            "project_id": whole_id("For update and finish: the project."),
            "name": text("For start: its name.", 120),
            "template": text(
                "For start: the template that fills in its stages and tasks."
            ),
            "starts_on": text(f"For start: {DATE}", 10),
            "target_date": text(f"For start: {DATE}", 10),
            "link": text("For start: a link to the plan.", 500),
            "health": choice_of(
                "For update: how it goes.", dict(ProjectUpdate.HEALTH_CHOICES)
            ),
            "details": text("For update: what changed.", 4000),
        },
        ("action",),
        "action",
        PROJECT_ACTIONS,
        _plan_project,
        ("project_id", "name"),
    ),
)
