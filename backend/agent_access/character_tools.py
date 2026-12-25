"""The pilot's own characters (#3850): which one is the main, its tags, the
EVE account it is on, and whether it is for fleets.

Each saves with the website's own endpoint. Adding or removing a character,
and its EVE sign-in, stay on the site.
"""

from __future__ import annotations

from capabilities import training
from capabilities.endpoints.get_accounts import get_accounts
from capabilities.endpoints.patch_character import patch_character
from capabilities.endpoints.put_account import put_account
from capabilities.endpoints.schemas import (
    AccountMoveRequest,
    CharacterPatchRequest,
)
from capabilities.models import CharacterTrainingSettings
from eveonline.endpoints.characters.put_primary import put_primary_character
from eveonline.endpoints.characters.tags.delete_character_tag import (
    delete_character_tag,
)
from eveonline.endpoints.characters.tags.get_character_tags import (
    get_character_tags,
)
from eveonline.endpoints.characters.tags.get_tags import get_tags
from eveonline.endpoints.characters.tags.post_character_tags import (
    post_character_tags,
)
from eveonline.helpers.characters import (
    user_characters,
    user_primary_character,
)

from . import site_calls
from .arguments import choice_of, misfit, need, text
from .models import AgentArea
from .plans import shown
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match

NEW_ACCOUNT, NO_ACCOUNT = "new", "none"
OWN_ACCOUNT = "on an account of its own"


def _right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


CHARACTER_ACTIONS = {
    "make_main": _right_away(
        "Did the pilot name this character as their new main?",
        "Does the pilot know their corporation and access on the site follow "
        "their main?",
    ),
    "add_tag": _right_away("Did the pilot say this character does that?"),
    "remove_tag": _right_away(
        "Did the pilot say this character no longer does that?"
    ),
    "move_account": _right_away(
        "Did the pilot say which characters share an EVE account?"
    ),
    "not_for_fleets": _right_away(
        "Does the pilot want this character left out of fleet readiness?"
    ),
    "for_fleets": _right_away(
        "Does the pilot want this character counted for fleets again?"
    ),
}


def _plan_main(user, who) -> Plan:
    def now() -> str:
        main = user_primary_character(user)
        return main.character_name if main else "none"

    return Plan(
        target="The pilot's main character",
        before=now(),
        after=who.character_name,
        save=lambda: site_calls.call(
            user, put_primary_character, character_id=who.character_id
        ),
        now=now,
    )


def _plan_tag(user, who, args: dict, verb: str) -> Plan:
    def saved() -> dict[int, str]:
        rows = site_calls.call(
            user, get_character_tags, character_id=who.character_id
        )
        return {row["id"]: row["title"] for row in rows}

    def words(tags: dict[int, str]) -> str:
        return shown([tags[key] for key in sorted(tags)])

    every = {
        str(row["id"]): (row["title"], row)
        for row in site_calls.call(user, get_tags)
    }
    tag = one_match("tag", need(args, "tag", verb), every)
    tags = saved()
    before = words(tags)
    if verb == "add_tag":
        tags[tag["id"]] = tag["title"]
    else:
        tags.pop(tag["id"], None)

    def save():
        if verb == "add_tag":
            site_calls.call(
                user,
                post_character_tags,
                character_id=who.character_id,
                payload=[tag["id"]],
            )
        else:
            site_calls.call(
                user,
                delete_character_tag,
                character_id=who.character_id,
                tag_id=tag["id"],
            )

    return Plan(
        target=f"{who.character_name}'s tags",
        before=before,
        after=words(tags),
        save=save,
        now=lambda: words(saved()),
        about={
            "effect": "From now on this character's tags are the pilot's "
            "own, and no longer filled in from its skills."
        },
    )


def _account_text(account: dict | None) -> str:
    if account is None:
        return "on no account"
    if not account["characters"]:
        return OWN_ACCOUNT
    return (
        f"on account {account['number']} with "
        f"{', '.join(sorted(account['characters']))}"
    )


def _plan_account(user, who, args: dict, verb: str) -> Plan:
    def options() -> dict:
        return site_calls.call(
            user, get_accounts, character_id=who.character_id
        )

    def now() -> str:
        found = options()
        return _account_text(
            next((a for a in found["accounts"] if a["current"]), None)
        )

    wanted = need(args, "account", verb).strip().casefold()
    before = now()
    if wanted == NEW_ACCOUNT:
        move, after = AccountMoveRequest(new_account=True), OWN_ACCOUNT
    elif wanted == NO_ACCOUNT:
        move, after = AccountMoveRequest(), _account_text(None)
    else:
        accounts = {
            str(a["number"]): (
                ", ".join(a["characters"]) or f"Account {a['number']}",
                a,
            )
            for a in options()["accounts"]
        }
        account = one_match("account", wanted, accounts)
        if account["full"]:
            raise misfit(
                f"Account {account['number']} already has "
                f"{training.CHARACTERS_PER_ACCOUNT} characters."
            )
        move = AccountMoveRequest(account=account["number"])
        after = _account_text(account)
    return Plan(
        target=f"{who.character_name}'s EVE account",
        before=before,
        after=after,
        save=lambda: site_calls.call(
            user,
            put_account,
            character_id=who.character_id,
            payload=move,
        ),
        now=now,
    )


def _plan_fleets(user, who, verb: str) -> Plan:
    words = {True: "not for fleets", False: "for fleets"}

    def now() -> str:
        return words[
            CharacterTrainingSettings.objects.filter(
                character=who, not_for_fleets=True
            ).exists()
        ]

    left_out = verb == "not_for_fleets"
    return Plan(
        target=f"{who.character_name} in fleet readiness",
        before=now(),
        after=words[left_out],
        save=lambda: site_calls.call(
            user,
            patch_character,
            character_id=who.character_id,
            payload=CharacterPatchRequest(not_for_fleets=left_out),
        ),
        now=now,
    )


def _plan_character(user, args: dict) -> Plan:
    verb = args["action"]
    who = one_match(
        "character",
        args["character"],
        {
            str(c.character_id): (c.character_name, c)
            for c in user_characters(user)
        },
    )
    if verb == "make_main":
        return _plan_main(user, who)
    if verb in ("add_tag", "remove_tag"):
        return _plan_tag(user, who, args, verb)
    if verb == "move_account":
        return _plan_account(user, who, args, verb)
    return _plan_fleets(user, who, verb)


CHARACTER_TOOLS = (
    ChangeTool(
        "change_my_characters",
        AgentArea.SHIPS,
        "Change one of the pilot's own characters: make it the main, add or "
        "remove a tag, say which EVE account it is on, or leave it out of "
        "fleets. Characters are added and removed on the site.",
        {
            "character": text(
                "One of the pilot's own characters, by name or id."
            ),
            "action": choice_of("What to do.", CHARACTER_ACTIONS),
            "tag": text("For add_tag and remove_tag: the tag, by title."),
            "account": text(
                "For move_account: new, none, or the account by its number "
                "or by a character on it.",
                100,
            ),
        },
        ("character", "action"),
        "action",
        CHARACTER_ACTIONS,
        _plan_character,
        ("character", "action"),
    ),
)
