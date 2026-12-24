"""Tools that change the pilot's own things (#3850, step 2): fleet sign-ups,
tasks, training and preferences.

Each works out one change (`rules.Plan`) and saves it with the website's own
endpoint function (`site_calls.call`), so the pilot's rights and the site's
checks are the same as in the browser. The preview, the code, the reason
and every other rule are in `rules.py`.
"""

from __future__ import annotations

import json
from collections import Counter

from django.utils import timezone

from capabilities import training
from capabilities.endpoints.delete_goal import delete_goal
from capabilities.endpoints.get_ships import get_ships
from capabilities.endpoints.patch_goal import patch_goal
from capabilities.endpoints.post_goal import post_goal
from capabilities.models import CharacterShipGoal
from capabilities.endpoints.schemas import GoalPatchRequest, GoalRequest
from eveonline.helpers.characters import user_characters
from fleets.endpoints.fleet.delete_fleet_role_volunteer import (
    delete_fleet_role_volunteer,
)
from fleets.endpoints.fleet.fleet_coming import (
    CLOSED,
    delete_fleet_coming,
    get_fleet_coming,
    post_fleet_coming,
)
from fleets.endpoints.fleet.post_fleet_role_volunteer import (
    create_fleet_role_volunteer,
)
from fleets.endpoints.fleet.put_fleet_my_ship_volunteers import (
    set_my_ship_volunteers,
)
from fleets.endpoints.schemas import (
    CreateEveFleetRoleVolunteerRequest,
    SetMyShipVolunteersRequest,
    ShipSelection,
)
from fleets.helpers.composition import fleet_composition
from fleets.models import EveFleet, EveFleetRoleVolunteer
from notifications import router as notifications
from notifications.types.agent import SIGN_IN_KEY
from taskboard.endpoints.get_preferences import (
    get_preferences as get_task_preferences,
)
from taskboard.endpoints.get_task import get_task
from taskboard.endpoints.patch_preferences import patch_preferences
from taskboard.endpoints.post_task_action import post_task_action
from taskboard.endpoints.post_task_comment import post_task_comment
from taskboard.models import Task, TaskComment
from taskboard.schemas import TaskCommentRequest, TaskPreferencesPatch
from taskboard.services import SNOOZE
from users import router as users
from users.schemas import (
    DesktopSettingsPatchSchema,
    DiscordNicknamePatchSchema,
)

from . import site_calls
from .models import AgentArea
from .rules import (
    FITTING_VALUE,
    RIGHT_AWAY,
    Action,
    ChangeTool,
    Plan,
    RuleRefused,
    one_match,
)
from .site_calls import NOT_FOUND, SiteRefused

ON_OFF = {"on": True, "off": False}


def _text(description: str, longest: int = 200) -> dict:
    return {
        "type": "string",
        "description": description,
        "maxLength": longest,
    }


def _id(description: str) -> dict:
    return {
        "type": "integer",
        "description": description,
        "minimum": 1,
        "maximum": 2**63 - 1,
    }


def _verbs(description: str, actions: dict) -> dict:
    return {
        "type": "string",
        "description": description,
        "enum": list(actions),
    }


def _misfit(problem: str) -> RuleRefused:
    return RuleRefused(
        FITTING_VALUE, problem, "the same call with that put right."
    )


def _need(args: dict, name: str, verb: str) -> str:
    """An argument this action can't do without."""
    value = args.get(name)
    if isinstance(value, str) and value.strip():
        return value
    raise _misfit(f"{verb} needs {name}.")


def _characters(user) -> dict:
    return {
        str(c.character_id): (c.character_name, c)
        for c in user_characters(user)
    }


def _character(user, args: dict, verb: str):
    return one_match(
        "character", _need(args, "character", verb), _characters(user)
    )


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


# Fleet sign-ups ----------------------------------------------------------

FLEET_ACTIONS = {
    "coming": _right_away(
        "Are these the characters and ships the pilot wants to bring?",
        "Is the pilot free at the fleet's start time?",
    ),
    "not_coming": _right_away(
        "Did the pilot say they aren't coming with any character?"
    ),
    "bring_ship": _right_away(
        "Did the pilot pick this ship for this character?",
    ),
    "leave_character": _right_away(
        "Which characters still come, and is that what the pilot wants?"
    ),
    "lead_logi": _right_away("Did the pilot offer to lead the logi?"),
    "stop_leading_logi": _right_away(
        "Did the pilot say they won't lead the logi?"
    ),
}


def _my_logi(user, fleet_id: int) -> list[EveFleetRoleVolunteer]:
    return list(
        EveFleetRoleVolunteer.objects.filter(
            eve_fleet_id=fleet_id,
            role=EveFleetRoleVolunteer.ROLE_LOGI_ANCHOR,
            character_id__in=[c.character_id for c in user_characters(user)],
        ).order_by("character_name", "pk")
    )


def _fit_names(entries: list) -> dict[str, str]:
    """Each fit the fleet wants, by key. A fit the FC typed in goes by its
    hull: its name is someone's own words. Two alike also show their key."""
    names = {
        e.key: e.name if e.fitting_id else e.ship_name or "Ship"
        for e in entries
    }
    seen = Counter(names.values())
    return {
        key: f"{name} ({key})" if seen[name] > 1 else name
        for key, name in names.items()
    }


def _sign_up_text(coming: bool, ships: dict, logi: list[str]) -> str:
    """One pilot's answer: `ships` is character name to ship name."""
    if ships:
        text = "coming: " + ", ".join(
            f"{who} in {ship}" for who, ship in sorted(ships.items())
        )
    else:
        text = "coming, no ship picked" if coming else "not coming"
    if logi:
        text += f"; Logi FC: {', '.join(sorted(logi))}"
    return text


def _fleet_answer(user, args: dict, data: dict, fits: dict, ships, logi):
    """(save, coming, ships, logi) once this answer is given."""
    fleet_id, verb = args["fleet_id"], args["answer"]

    def saving(function, **values):
        return lambda: site_calls.call(
            user, function, fleet_id=fleet_id, **values
        )

    if verb == "coming":
        ships = ships or {
            pick["character_name"]: fits[pick["key"]][0]
            for pick in data["plan"]
        }
        return saving(post_fleet_coming), True, ships, logi
    if verb == "not_coming":
        return saving(delete_fleet_coming), False, {}, logi
    if verb == "stop_leading_logi":
        mine = _my_logi(user, fleet_id)

        def stop():
            for volunteer in mine:
                saving(
                    delete_fleet_role_volunteer, volunteer_id=volunteer.pk
                )()

        return stop, data["coming"], ships, []

    who = _character(user, args, verb)
    if verb == "lead_logi":
        role = CreateEveFleetRoleVolunteerRequest(
            character_id=who.character_id,
            role=EveFleetRoleVolunteer.ROLE_LOGI_ANCHOR,
        )
        return (
            saving(create_fleet_role_volunteer, payload=role),
            data["coming"],
            ships,
            sorted({*logi, who.character_name}),
        )
    ship = ShipSelection(character_id=who.character_id)
    left = ships.pop(who.character_name, None)
    if verb == "bring_ship":
        fit = one_match("ship", _need(args, "ship", verb), fits)
        ships[who.character_name] = fits[fit.key][0]
        if fit.fitting_id:
            ship.fitting_id = fit.fitting_id
        else:
            ship.fleet_fitting_id = fit.fleet_fitting_id
    chosen = SetMyShipVolunteersRequest(selections=[ship])
    return (
        saving(set_my_ship_volunteers, payload=chosen),
        # Taking off a character who brings nothing changes nothing: a pilot
        # who comes with no ship picked says not_coming.
        bool(ships) or (data["coming"] and not left),
        ships,
        logi,
    )


def _plan_fleet(user, args: dict) -> Plan:
    fleet_id = args["fleet_id"]
    if site_calls.private_fleet(fleet_id):
        raise SiteRefused(NOT_FOUND)

    def answer():
        data = site_calls.call(user, get_fleet_coming, fleet_id=fleet_id)
        ships = {
            c["character_name"]: names.get(c["key"])
            or (
                f"another ship ({c['key']})"
                if c["key"].startswith("m:")
                else c["ship_name"]
            )
            for c in data["characters"]
            if c["key"]
        }
        logi = [v.character_name for v in _my_logi(user, fleet_id)]
        return data, ships, logi

    def now() -> str:
        data, ships, logi = answer()
        return _sign_up_text(data["coming"], ships, logi)

    fleet = EveFleet.objects.filter(pk=fleet_id).first()
    if fleet is None:
        raise SiteRefused(NOT_FOUND)
    entries = fleet_composition(fleet)
    names = _fit_names(entries)
    data, ships, logi = answer()
    if fleet.status in CLOSED:
        raise SiteRefused("This fleet is over")
    if not data["characters"]:
        raise SiteRefused("Add a character first")
    # The fits this pilot may bring: Academy ones are for the Academy.
    fits = {
        entry.key: (names[entry.key], entry)
        for entry in entries
        if data["can_fly_academy"] or not entry.is_academy
    }
    before = _sign_up_text(data["coming"], ships, logi)

    save, coming, ships, logi = _fleet_answer(
        user, args, data, fits, dict(ships), logi
    )

    return Plan(
        target=f"Your answer to fleet {fleet_id}",
        before=before,
        after=_sign_up_text(coming, ships, logi),
        save=save,
        now=now,
        about={
            "fleet_starts": fleet.start_time.isoformat(),
            "ships_wanted": {
                key: name for key, (name, _) in list(fits.items())[:60]
            },
        },
    )


# Tasks -------------------------------------------------------------------

TASK_ACTIONS = {
    "done": _right_away("How do you know the work is finished?"),
    "later": _right_away("Is it fine that this task is quiet for a week?"),
    "not_now": _right_away(
        "Did the pilot say they don't want this suggestion?"
    ),
    "bring_back": _right_away("Does the pilot want this task again?"),
    "take": _right_away(
        "Did the pilot say they will do this work for their team?"
    ),
    "hand_back": _right_away(
        "Does the pilot know it goes back to whoever gave it, or their team?"
    ),
    "comment": _right_away(
        "Did the pilot agree to these words?",
        "Everyone who can see the task can read it. Is that fine?",
    ),
}
# The site's names for these.
SITE_ACTIONS = {"later": "snooze"}


def _task_text(user, task_id: int) -> str:
    task = Task.objects.get(pk=task_id)
    if task.status != Task.STATUS_OPEN:
        return task.get_status_display().lower()
    if task.user_id is None:
        text = "open, nobody has it"
    elif task.user_id == user.pk:
        text = "open, yours"
    else:
        text = "open, with someone else"
    return text + _quiet(task)


def _quiet(task: Task) -> str:
    until = task.snoozed_until
    if until and until > timezone.now():
        return f", quiet until {until:%Y-%m-%d}"
    return ""


def _comments_text(task_id: int) -> str:
    count = TaskComment.objects.filter(task_id=task_id).count()
    return f"{count} comments"


def _status_text(status: str) -> str:
    return str(dict(Task.STATUS_CHOICES)[status]).lower()


def _plan_task(user, args: dict) -> Plan:
    task_id, verb = args["task_id"], args["action"]
    seen = site_calls.call(user, get_task, task_id=task_id)
    # A task about a private fleet answers like one that doesn't exist.
    seen = site_calls.clean(seen)
    task = Task.objects.get(pk=task_id)
    about = {"title": seen["title"]}
    if verb == "done" and task.recurrence:
        about["repeats"] = "The next one opens when this one is done."
    if verb == "comment":
        body = _need(args, "text", verb).strip()
        count = TaskComment.objects.filter(task_id=task_id).count()
        return Plan(
            target=f"Task {task_id}",
            before=_comments_text(task_id),
            after=f"{count + 1} comments",
            save=lambda: site_calls.call(
                user,
                post_task_comment,
                task_id=task_id,
                payload=TaskCommentRequest(body=body),
            ),
            now=lambda: _comments_text(task_id),
            about={**about, "comment": body},
            text=body,
        )
    before = _task_text(user, task_id)
    after = _task_after(user, task, verb)
    if after != before and SITE_ACTIONS.get(verb, verb) not in seen["actions"]:
        raise SiteRefused(
            "The pilot can't do that with this task now. They can: "
            f"{_can(seen['actions'])}."
        )
    return Plan(
        target=f"Task {task_id}",
        before=before,
        after=after,
        save=lambda: site_calls.call(
            user,
            post_task_action,
            task_id=task_id,
            action=SITE_ACTIONS.get(verb, verb),
        ),
        now=lambda: _task_text(user, task_id),
        about=about,
        old={
            "status": task.status,
            "user_id": task.user_id,
            "detail": task.detail,
            "close_note": task.close_note,
            "closed_at": _iso(task.closed_at),
            "claimed_at": _iso(task.claimed_at),
            "snoozed_until": _iso(task.snoozed_until),
        },
    )


def _iso(when) -> str | None:
    return when.isoformat() if when else None


def _can(actions: list[str]) -> str:
    ours = [
        verb
        for verb in TASK_ACTIONS
        if SITE_ACTIONS.get(verb, verb) in actions
    ]
    return ", ".join([*ours, "comment"])


def _task_after(user, task: Task, verb: str) -> str:
    """What `_task_text` says once this action is done."""
    until = timezone.now() + SNOOZE
    if verb == "hand_back":
        if task.team_kind:
            return "open, nobody has it" + _quiet(task)
        if task.created_by_id and task.created_by_id != user.pk:
            return "open, with someone else" + _quiet(task)
        return _status_text(Task.STATUS_CANCELLED)
    return {
        "done": _status_text(Task.STATUS_DONE),
        "later": f"open, yours, quiet until {until:%Y-%m-%d}",
        "not_now": _status_text(Task.STATUS_STOPPED),
        "bring_back": "open, yours" + _quiet(task),
        "take": "open, yours" + _quiet(task),
    }[verb]


# Training ----------------------------------------------------------------

TRAINING_ACTIONS = {
    "add": _right_away(
        "Is this the character the pilot wants to train?",
        "Which of the pilot's doctrines needs this ship?",
    ),
    "remove": _right_away("Did the pilot say to stop training for it?"),
    "train_first": _right_away(
        "Does the pilot want this before what is first now?"
    ),
    "to_ready": _right_away(
        "Is enough to fly it in fleets what the pilot wants?"
    ),
    "to_optimal": _right_away(
        "Does the pilot want the extra training time this adds?"
    ),
}


def _ship_name(name: str) -> str:
    """A fit's name as the training pages show it."""
    return training.NAME_TAG.sub("", name) or name


def _queue(character_id: int) -> list[tuple[int, str, str]]:
    """(fitting id, ship, target) in training order."""
    goals = CharacterShipGoal.objects.filter(
        character__character_id=character_id
    ).select_related("fitting")
    return [
        (goal.fitting_id, _ship_name(goal.fitting.name), goal.target)
        for goal in goals.order_by("position", "pk")
    ]


def _queue_text(queue: list) -> str:
    return (
        ", ".join(
            f"{number}. {name} to {target}"
            for number, (_, name, target) in enumerate(queue, 1)
        )
        or "nothing"
    )


def _plan_training(user, args: dict) -> Plan:
    verb = args["action"]
    who = _character(user, args, verb)
    wanted = _need(args, "ship", verb)
    queue = _queue(who.character_id)
    before = _queue_text(queue)
    if verb == "add":
        ships = site_calls.call(user, get_ships, character_id=who.character_id)
        options = {
            str(ship["fitting_id"]): (ship["name"], ship) for ship in ships
        }
        ship = one_match("ship", wanted, options)
        fitting_id = ship["fitting_id"]
        if fitting_id not in {row[0] for row in queue}:
            queue.append((fitting_id, ship["name"], "ready"))
    else:
        row = one_match(
            "ship", wanted, {str(row[0]): (row[1], row) for row in queue}
        )
        fitting_id, place = row[0], queue.index(row)
        if verb == "remove":
            queue.remove(row)
        elif verb == "train_first":
            queue.insert(0, queue.pop(place))
        else:
            queue[place] = (*row[:2], verb.removeprefix("to_"))

    def save():
        values = {"character_id": who.character_id}
        if verb == "add":
            function = post_goal
            values["payload"] = GoalRequest(fitting_id=fitting_id)
        elif verb == "remove":
            function = delete_goal
            values["fitting_id"] = fitting_id
        else:
            function = patch_goal
            values["fitting_id"] = fitting_id
            values["payload"] = (
                GoalPatchRequest(first=True)
                if verb == "train_first"
                else GoalPatchRequest(target=verb.removeprefix("to_"))
            )
        site_calls.call(user, function, **values)

    return Plan(
        target=f"{who.character_name}'s ships to train for",
        before=before,
        after=_queue_text(queue),
        save=save,
        now=lambda: _queue_text(_queue(who.character_id)),
    )


# Preferences -------------------------------------------------------------

_MESSAGES = "Which messages will the pilot get or miss after this?"
PREFERENCE_ACTIONS = {
    "notification": _right_away(_MESSAGES),
    "topic": _right_away(_MESSAGES),
    "nickname": _right_away(
        "Does the pilot want to be shown as this character on Discord?"
    ),
    "show_suggestions": _right_away("Did the pilot ask for this switch?"),
    "pause_tasks": _right_away(
        "Does the pilot know paused tasks don't remind them?"
    ),
    "task_dm_weekly": _right_away(_MESSAGES),
    "task_dm_reminders": _right_away(_MESSAGES),
    "task_dm_assigned": _right_away(_MESSAGES),
    "quiet_hours": _right_away(
        "Are these hours in EVE time, not the pilot's own time zone?"
    ),
    "app_setting": _right_away(
        "What will look or work differently in the desktop app?"
    ),
}
TASK_SWITCHES = {
    "show_suggestions": "show_suggestions",
    "pause_tasks": "paused",
    "task_dm_weekly": "dm_weekly",
    "task_dm_reminders": "dm_reminders",
    "task_dm_assigned": "dm_assigned",
}


def _on_off(value: bool) -> str:
    return "on" if value else "off"


def _switch(args: dict, verb: str) -> bool:
    value = _need(args, "value", verb).strip().lower()
    if value not in ON_OFF:
        raise _misfit(f"{verb} takes the value on or off.")
    return ON_OFF[value]


def _notification_types(user) -> dict:
    data = site_calls.call(user, notifications.get_preferences)
    return {
        row["key"]: (row["label"], row)
        for feature in data
        for row in feature["types"]
        # The DM about a new sign-in is how a pilot notices an app they
        # didn't connect. An assistant never switches it.
        if row["key"] != SIGN_IN_KEY
    }


def _plan_notification(user, args: dict, verb: str) -> Plan:
    wanted = _need(args, "name", verb)
    value = _switch(args, verb)
    row = one_match("notification", wanted, _notification_types(user))
    channels = {c["channel"]: (c["channel"], c) for c in row["channels"]}
    channel = args.get("channel") or (
        next(iter(channels)) if len(channels) == 1 else ""
    )
    channel = one_match("channel", channel, channels)["channel"]

    def now() -> str:
        found = _notification_types(user)[row["key"]][1]["channels"]
        return next(
            _on_off(c["enabled"]) for c in found if c["channel"] == channel
        )

    return Plan(
        target=f"{row['label']} on {channel}",
        before=now(),
        after=_on_off(value),
        save=lambda: site_calls.call(
            user,
            notifications.put_preferences,
            payload=notifications.PreferenceUpdateRequest(
                preferences=[
                    {
                        "notification_type": row["key"],
                        "channel": channel,
                        "enabled": value,
                    }
                ]
            ),
        ),
        now=now,
        about={"about": row["description"]},
    )


def _plan_topic(user, args: dict, verb: str) -> Plan:
    value = _switch(args, verb)
    topics = {
        key: option
        for key, option in _notification_types(user).items()
        if option[1]["supports_topic_subscription"]
    }
    row = one_match("topic", _need(args, "name", verb), topics)

    def now() -> str:
        found = _notification_types(user)[row["key"]][1]
        return _on_off(found["topic_subscribed"])

    function = (
        notifications.subscribe_topic
        if value
        else notifications.unsubscribe_topic
    )
    return Plan(
        target=f"Topic {row['label']}",
        before=now(),
        after=_on_off(value),
        save=lambda: site_calls.call(user, function, type_key=row["key"]),
        now=now,
        about={"about": row["description"]},
    )


def _plan_nickname(user, args: dict, verb: str) -> Plan:
    main = "your main character"

    def now() -> str:
        data = site_calls.call(user, users.get_discord_nickname)
        return next(
            (
                option["character_name"]
                for option in data["options"]
                if option["character_id"] == data["character_id"]
            ),
            main,
        )

    data = site_calls.call(user, users.get_discord_nickname)
    if not data["options"]:
        raise SiteRefused("Discord account not linked.")
    options = {"main": (main, (None, main))} | {
        str(o["character_id"]): (
            o["character_name"],
            (o["character_id"], o["character_name"]),
        )
        for o in data["options"]
    }
    character_id, name = one_match(
        "character", _need(args, "value", verb), options
    )
    return Plan(
        target="The character your Discord nickname shows",
        before=now(),
        after=name,
        save=lambda: site_calls.call(
            user,
            users.patch_discord_nickname,
            payload=DiscordNicknamePatchSchema(character_id=character_id),
        ),
        now=now,
    )


def _plan_task_switch(user, args: dict, verb: str) -> Plan:
    name, value = TASK_SWITCHES[verb], _switch(args, verb)

    def now() -> str:
        return _on_off(site_calls.call(user, get_task_preferences)[name])

    return Plan(
        target=verb.replace("_", " ").capitalize(),
        before=now(),
        after=_on_off(value),
        save=lambda: site_calls.call(
            user,
            patch_preferences,
            payload=TaskPreferencesPatch(**{name: value}),
        ),
        now=now,
    )


def _hours(value: str) -> tuple[int, int] | None:
    text = value.strip().lower()
    if text == "none":
        return None
    parts = [part.strip() for part in text.split("-")]
    if len(parts) == 2 and all(
        p.isascii() and p.isdigit() and len(p) <= 2 for p in parts
    ):
        start, end = int(parts[0]), int(parts[1])
        if start <= 23 and end <= 23 and start != end:
            return start, end
    raise _misfit(
        "quiet_hours takes two different hours from 0 to 23 in EVE time, "
        "such as 22-6, or none."
    )


def _plan_quiet_hours(user, args: dict, verb: str) -> Plan:
    hours = _hours(_need(args, "value", verb))

    def now() -> str:
        prefs = site_calls.call(user, get_task_preferences)
        if prefs["quiet_start"] is None or prefs["quiet_end"] is None:
            return "none"
        return f"{prefs['quiet_start']}-{prefs['quiet_end']}"

    return Plan(
        target="Quiet hours for task messages, in EVE time",
        before=now(),
        after=f"{hours[0]}-{hours[1]}" if hours else "none",
        save=lambda: site_calls.call(
            user,
            patch_preferences,
            payload=(
                TaskPreferencesPatch(quiet_start=hours[0], quiet_end=hours[1])
                if hours
                else TaskPreferencesPatch(clear_quiet_hours=True)
            ),
        ),
        now=now,
    )


def _plan_app_setting(user, args: dict, verb: str) -> Plan:
    """A switch, number or word the desktop app saved. The site doesn't know
    the app's settings, so only one that exists changes, to the same type."""

    def values() -> dict:
        return site_calls.call(user, users.get_desktop_settings)["values"]

    simple = {
        key.casefold(): (key, key)
        for key, value in values().items()
        if isinstance(value, (bool, int, float, str))
    }
    key = one_match("app setting", _need(args, "name", verb), simple)
    old, text = values()[key], _need(args, "value", verb)
    if isinstance(old, bool):
        new = _switch(args, verb)
    elif isinstance(old, str):
        new = text
    else:
        try:
            new = type(old)(text)
            json.dumps(new, allow_nan=False)
        except (ValueError, OverflowError) as e:
            raise _misfit(f"{key} is a number, such as {old}.") from e

    def shown(value) -> str:
        return _on_off(value) if isinstance(value, bool) else str(value)

    return Plan(
        target=f"Desktop app setting {key}",
        before=shown(old),
        after=shown(new),
        save=lambda: site_calls.call(
            user,
            users.patch_desktop_settings,
            payload=DesktopSettingsPatchSchema(values={key: new}),
        ),
        now=lambda: shown(values().get(key)),
    )


PREFERENCE_PLANS = {
    "notification": _plan_notification,
    "topic": _plan_topic,
    "nickname": _plan_nickname,
    "quiet_hours": _plan_quiet_hours,
    "app_setting": _plan_app_setting,
    **dict.fromkeys(TASK_SWITCHES, _plan_task_switch),
}


def _plan_preference(user, args: dict) -> Plan:
    verb = args["setting"]
    return PREFERENCE_PLANS[verb](user, args, verb)


CHARACTER = _text("One of the pilot's characters, by name or id.")
CHANGE_TOOLS = (
    ChangeTool(
        "answer_fleet",
        AgentArea.FLEETS,
        "Say whether the pilot comes to a fleet, and with what. coming "
        "signs up the ships the site suggests; bring_ship sets one "
        "character's ship; leave_character takes one character off; "
        "not_coming takes everyone off; lead_logi offers a character as "
        "Logi FC.",
        {
            "fleet_id": _id("The fleet, from list_fleets."),
            "answer": _verbs("The answer.", FLEET_ACTIONS),
            "character": _text(
                "For bring_ship, leave_character and lead_logi: one of the "
                "pilot's characters, by name or id."
            ),
            "ship": _text(
                "For bring_ship: a fit the fleet wants, by name or by the "
                "key a preview lists."
            ),
        },
        ("fleet_id", "answer"),
        "answer",
        FLEET_ACTIONS,
        _plan_fleet,
        ("fleet_id",),
    ),
    ChangeTool(
        "plan_training",
        AgentArea.SHIPS,
        "Change one character's queue of doctrine ships to train for: add "
        "or remove a ship, train one first, or train one to Ready or "
        "Optimal. check_readiness shows what is missing.",
        {
            "character": CHARACTER,
            "ship": _text("The fit, by name or fitting id."),
            "action": _verbs("What to do with it.", TRAINING_ACTIONS),
        },
        ("character", "ship", "action"),
        "action",
        TRAINING_ACTIONS,
        _plan_training,
        ("character",),
    ),
    ChangeTool(
        "act_on_task",
        AgentArea.TASKS,
        "Act on one task: done, later (quiet for a week), not_now (stop a "
        "suggestion), bring_back, take (a team's task), hand_back, or "
        "comment.",
        {
            "task_id": _id("The task, from get_my_tasks."),
            "action": _verbs("What to do with it.", TASK_ACTIONS),
            "text": _text("For comment: the words to post.", 2000),
        },
        ("task_id", "action"),
        "action",
        TASK_ACTIONS,
        _plan_task,
        ("task_id",),
    ),
    ChangeTool(
        "change_my_preferences",
        AgentArea.TASKS,
        "Change one of the pilot's own settings: notifications and topics, "
        "the character their Discord nickname shows, task suggestions, "
        "pauses, DMs and quiet hours, or a desktop app setting. "
        "get_my_tasks, section settings and those after it, shows them.",
        {
            "setting": _verbs("Which setting.", PREFERENCE_ACTIONS),
            "name": _text(
                "For notification, topic and app_setting: which one, by "
                "name or key."
            ),
            "channel": _text("For notification: discord, web or another."),
            "value": _text(
                "on or off. For nickname: a character, or main. For "
                "quiet_hours: EVE hours such as 22-6, or none."
            ),
        },
        ("setting", "value"),
        "setting",
        PREFERENCE_ACTIONS,
        _plan_preference,
        ("setting", "name"),
    ),
)
