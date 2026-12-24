"""What a pilot takes on for the alliance's industry orders, and their own
build plans (#3850, step 5).

Everything is saved by the website's own endpoint, for one of the pilot's own
characters. Nothing here marks a job delivered or a plan finished: a person
does that on the site.
"""

from __future__ import annotations

import hashlib
import json

from eveonline.models import EveCharacter
from industry.endpoints.orders.delete_order_blueprint_coordinator import (
    delete_order_blueprint_coordinator,
)
from industry.endpoints.orders.delete_order_lp_offer import (
    delete_order_lp_offer,
)
from industry.endpoints.orders.delete_order_mineral_coordinator import (
    delete_order_mineral_coordinator,
)
from industry.endpoints.orders.delete_order_pi_coordinator import (
    delete_order_pi_coordinator,
)
from industry.endpoints.orders.get_order import get_order
from industry.endpoints.orders.get_order_material_options import (
    get_order_material_options,
)
from industry.endpoints.orders.post_order_blueprint_coordinator import (
    post_order_blueprint_coordinator,
)
from industry.endpoints.orders.post_order_item_assignment import (
    post_order_item_assignment,
)
from industry.endpoints.orders.post_order_lp_offer import post_order_lp_offer
from industry.endpoints.orders.post_order_mineral_coordinator import (
    post_order_mineral_coordinator,
)
from industry.endpoints.orders.post_order_pi_coordinator import (
    post_order_pi_coordinator,
)
from industry.endpoints.orders.schemas import (
    BlueprintCoordinatorWriteRequest,
    OrderLpOfferRequest,
    PostOrderItemAssignmentRequest,
)
from industry.endpoints.planner.get_saved_plan import get_saved_plan
from industry.endpoints.planner.get_saved_plans import get_saved_plans
from industry.endpoints.planner.get_stock import get_stock
from industry.endpoints.planner.patch_saved_plan import patch_saved_plan
from industry.endpoints.planner.post_saved_plan import post_saved_plan
from industry.endpoints.planner.put_refining_help import put_refining_help
from industry.endpoints.planner.put_saved_plan import put_saved_plan
from industry.endpoints.planner.put_stock import put_stock
from industry.endpoints.planner.schemas import (
    BuildListRequestSchema,
    BuildProfitRequestSchema,
    PatchSavedPlanSchema,
    RefiningHelpRequestSchema,
)
from industry.helpers.build_batch import read_build_list
from industry.helpers.order_supply import order_lp_needs
from industry.helpers.plan_stock import parse_stock_paste
from industry.helpers.refiners import own_refiners, pick_refiner
from industry.models import (
    IndustryOrder,
    IndustryOrderLpOffer,
    RefiningHelper,
)
from onboarding.orders_gate import require_current_orders_onboarding

from . import site_calls
from .arguments import choice_of, misfit, need, text, whole_id
from .change_tools import _character as own_character
from .models import AgentArea
from .rules import RIGHT_AWAY, Action, ChangeTool, Plan, one_match
from .site_calls import SiteRefused

MOST_SHOWN = 50


def right_away(*questions: str) -> Action:
    return Action(questions, RIGHT_AWAY)


def number(args: dict, name: str, verb: str) -> int:
    """A whole number this action can't do without."""
    if args.get(name) is None:
        raise misfit(f"{verb} needs {name}.")
    return args[name]


def amounts(rows: list[dict]) -> str:
    """ "5 × Rifter, 1 × Slasher"."""
    return (
        ", ".join(f"{row['quantity']:,} × {row['name']}" for row in rows)
        or "nothing"
    )


def marked(rows: list) -> str:
    """A few letters that change when any row does."""
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:8]


def pasted_list(lines: list[dict], nothing: str) -> str:
    """A pasted list in a few words that change when any line does. The list
    itself can be thousands of lines."""
    if not lines:
        return nothing
    rows = sorted((row["type_id"], row["quantity"]) for row in lines)
    return f"a pasted list of {len(rows):,} items (list {marked(rows)})"


def parse_paste(paste: str | None) -> tuple[list[dict], list[str]]:
    """(lines, names nobody knows) of a pasted item list."""
    found = parse_stock_paste(paste)
    lines = [
        {"type_id": type_id, "name": name, "quantity": found.by_name[name]}
        for name, type_id in found.name_to_type_id.items()
    ]
    return lines, found.unresolved_names


def read_paste(args: dict, verb: str) -> tuple[list[dict], list[str]]:
    """The pasted list this action can't do without."""
    lines, unknown = parse_paste(need(args, "paste", verb))
    if not lines:
        raise misfit("Nothing in the paste is an item we know.")
    return lines, unknown


# Orders --------------------------------------------------------------------

# What a pilot can offer to supply: the order's field that lists who does,
# the one with what may be picked, and the endpoints.
SUPPLIES = {
    "minerals": (
        "mineral_coordinators",
        "mineral_options",
        post_order_mineral_coordinator,
        delete_order_mineral_coordinator,
    ),
    "planetary_goods": (
        "pi_coordinators",
        "pi_options",
        post_order_pi_coordinator,
        delete_order_pi_coordinator,
    ),
    "blueprints": (
        "blueprint_coordinators",
        "items",
        post_order_blueprint_coordinator,
        delete_order_blueprint_coordinator,
    ),
}

WORK_ACTIONS = {
    "take_job": right_away(
        "Did the pilot name this item, this amount and this character?",
        "Does the pilot know that the site has no way to hand a job back?",
        "Can they deliver by the order's date?",
    ),
    "supply": right_away(
        "Did the pilot offer to supply exactly these?",
        "Is anything they supply now missing from the new list, and is that "
        "what they want?",
    ),
    "stop_supplying": right_away(
        "Did the pilot say they won't supply these anymore?"
    ),
    "offer_lp": right_away(
        "Did the pilot name this amount of LP, and do they have it?"
    ),
    "take_back_lp": right_away("Did the pilot say to take the offer back?"),
}


def _may_take_part(user) -> None:
    """The site's own no, on the preview already."""
    denied = require_current_orders_onboarding(site_calls.site_request(user))
    if denied is not None:
        body = denied[1]
        raise SiteRefused(
            body["detail"] if isinstance(body, dict) else body.detail
        )


def _job(order: dict, item_id: int, who) -> tuple[int, bool]:
    """How many of a line this character has, and whether with blueprints."""
    for item in order["items"]:
        for row in item["assignments"]:
            if (item["id"], row["character_id"]) == (
                item_id,
                who.character_id,
            ):
                return row["quantity"], row["has_blueprints"]
    return 0, False


def _job_text(quantity: int, blueprints: bool) -> str:
    if not quantity:
        return "nothing taken"
    return f"{quantity:,} taken" + (", with blueprints" if blueprints else "")


def _plan_job(user, args: dict, read, order: dict, who) -> Plan:
    verb = args["action"]
    item = one_match(
        "item",
        need(args, "item", verb),
        {
            str(row["eve_type_id"]): (row["eve_type_name"], row)
            for row in order["items"]
        },
    )
    quantity = number(args, "quantity", verb)
    left = item["unassigned_quantity"]
    if quantity > left:
        raise misfit(
            f"{left:,} {item['eve_type_name']} are left to take on this "
            f"order, not {quantity:,}."
        )
    have, blueprints = _job(order, item["id"], who)
    bringing = args.get("has_blueprints", False)
    payload = PostOrderItemAssignmentRequest(
        character_id=who.character_id,
        quantity=quantity,
        has_blueprints=bringing,
    )
    return Plan(
        target=f"{who.character_name}'s {item['eve_type_name']} on order "
        f"{order['id']}",
        before=_job_text(have, blueprints),
        after=_job_text(have + quantity, blueprints or bringing),
        save=lambda: site_calls.call(
            user,
            post_order_item_assignment,
            order_id=order["id"],
            order_item_id=item["id"],
            payload=payload,
        ),
        now=lambda: _job_text(*_job(read(), item["id"], who)),
        about={
            "takes": quantity,
            "left_after": left - quantity,
            "needed_by": order["needed_by"],
            "no_way_back": "The site can't hand a job back. The order's "
            "owner is told about it.",
        },
        old={"quantity": have, "has_blueprints": blueprints},
    )


def _plan_supply(user, args: dict, read, order: dict, who) -> Plan:
    verb = args["action"]
    kind = need(args, "supplies", verb)
    rows, options, post, delete = SUPPLIES[kind]

    def supplied(data: dict) -> dict | None:
        return next(
            (
                row
                for row in data[rows]
                if row["character_id"] == who.character_id
            ),
            None,
        )

    def words(types) -> str:
        return ", ".join(sorted(types)) or "nothing"

    def now(data=None) -> str:
        row = supplied(data or read()) or {"eve_types": []}
        return words(kept["eve_type_name"] for kept in row["eve_types"])

    mine = supplied(order)
    if verb == "stop_supplying":
        after = words(())

        def save():
            site_calls.call(
                user, delete, order_id=order["id"], coordinator_id=mine["id"]
            )

    else:
        choices = {
            str(row["eve_type_id"]): (row["eve_type_name"], row)
            for row in (
                order
                if kind == "blueprints"
                else site_calls.call(
                    user, get_order_material_options, order_id=order["id"]
                )
            )[options]
        }
        picked = {
            row["eve_type_id"]: row["eve_type_name"]
            for row in (
                one_match(kind.replace("_", " "), name, choices)
                for name in need(args, "items", verb).split(",")
                if name.strip()
            )
        }
        after = words(picked.values())
        payload = BlueprintCoordinatorWriteRequest(
            character_id=who.character_id, eve_type_ids=sorted(picked)
        )

        def save():
            site_calls.call(user, post, order_id=order["id"], payload=payload)

    return Plan(
        target=f"The {kind.replace('_', ' ')} {who.character_name} supplies "
        f"for order {order['id']}",
        before=now(order),
        after=after,
        save=save,
        now=now,
        old={
            "eve_type_ids": [
                row["eve_type_id"] for row in (mine or {}).get("eve_types", ())
            ]
        },
    )


def _plan_lp(user, args: dict, read, order: dict, who) -> Plan:
    # pylint: disable=unused-argument
    verb = args["action"]
    needs = {
        str(row.corporation_id): (row.corporation_name, row)
        for row in order_lp_needs(IndustryOrder.objects.get(pk=order["id"]))
    }
    if not needs:
        raise misfit("This order doesn't need LP.")
    wanted = one_match("LP", need(args, "lp", verb), needs)

    def offer():
        return IndustryOrderLpOffer.objects.filter(
            order_id=order["id"],
            character=who,
            corporation_id=wanted.corporation_id,
        ).first()

    def now() -> str:
        row = offer()
        return f"{row.quantity:,} LP offered" if row else "no LP offered"

    mine = offer()
    if verb == "take_back_lp":
        after = "no LP offered"

        def save():
            site_calls.call(
                user,
                delete_order_lp_offer,
                order_id=order["id"],
                offer_id=mine.pk,
            )

    else:
        payload = OrderLpOfferRequest(
            character_id=who.character_id,
            corporation_id=wanted.corporation_id,
            quantity=number(args, "quantity", verb),
        )
        after = f"{payload.quantity:,} LP offered"

        def save():
            site_calls.call(
                user,
                post_order_lp_offer,
                order_id=order["id"],
                payload=payload,
            )

    return Plan(
        target=f"{who.character_name}'s {wanted.corporation_name} LP for "
        f"order {order['id']}",
        before=now(),
        after=after,
        save=save,
        now=now,
        about={"lp_the_order_needs": wanted.needed},
        old={"quantity": mine.quantity if mine else 0},
    )


WORK_PLANS = {
    "take_job": _plan_job,
    "supply": _plan_supply,
    "stop_supplying": _plan_supply,
    "offer_lp": _plan_lp,
    "take_back_lp": _plan_lp,
}


def _plan_work(user, args: dict) -> Plan:
    _may_take_part(user)

    def read() -> dict:
        return site_calls.call(user, get_order, order_id=args["order_id"])

    order = read()
    who = own_character(user, args, args["action"])
    return WORK_PLANS[args["action"]](user, args, read, order, who)


# Build plans ---------------------------------------------------------------

BUILD_ACTIONS = {
    "save_plan": right_away("Are these the items and amounts they want?"),
    "change_items": right_away(
        "Is this the whole new list, with what stays in the plan too?"
    ),
    "go_to_step": right_away("Did the pilot say they are at this step?"),
    "jobs_started": right_away("Did the pilot say the jobs are running?"),
    "jobs_not_started": right_away("Did the pilot say no jobs are running?"),
    "pick_refiner": right_away("Did the pilot pick this character?"),
    "message_when_ready": right_away(
        "Did the pilot ask for this message to be on, or off?"
    ),
    "paste_stock": right_away(
        "Is this everything the pilot has? It replaces what the planner "
        "counts now."
    ),
    "use_characters_stock": right_away(
        "Does the pilot want the pasted list gone?"
    ),
    "refine_for_others": right_away(
        "Does the pilot know that members see this character's name and "
        "yield, and can message them?"
    ),
}
ON_OFF = {"on": True, "off": False}


def _switch(args: dict, verb: str) -> bool:
    return ON_OFF[need(args, "switch", verb)]


def _read_items(args: dict, verb: str) -> tuple[list[dict], list[str]]:
    found = read_build_list(need(args, "paste", verb))
    if not found["items"]:
        raise misfit("Nothing in the paste is an item that can be built.")
    return found["items"], found["left_out"]


def _plan_new(user, args: dict) -> Plan:
    items, left_out = _read_items(args, args["action"])
    payload = BuildProfitRequestSchema(
        items=[
            {"type_id": row["type_id"], "quantity": row["quantity"]}
            for row in items
        ],
        location=args.get("location", ""),
    )

    def plans() -> list[str]:
        rows = site_calls.call(user, get_saved_plans)
        return [amounts(row["items"]) for row in rows]

    def words(names: list[str]) -> str:
        return "; ".join(sorted(names)) or "no plans"

    before = plans()
    return Plan(
        target="Your build plans",
        before=words(before),
        after=words([*before, amounts(items)]),
        save=lambda: site_calls.call(user, post_saved_plan, payload=payload),
        now=lambda: words(plans()),
        about={"adds": amounts(items), "left_out": left_out[:MOST_SHOWN]},
    )


def _items_of(plan: dict) -> str:
    return amounts(plan["items"])


def _changed_items(plan: dict, args: dict) -> tuple[object, str, dict]:
    """(payload, after, about) for a new list of items. What the pilot chose
    for an item that stays, such as its decryptor, stays too."""
    items, left_out = _read_items(args, "change_items")
    chosen = {row["type_id"]: row for row in plan["choice"]["items"]}
    payload = BuildProfitRequestSchema(
        **{
            **plan["choice"],
            "items": [
                {
                    **chosen.get(row["type_id"], {}),
                    "type_id": row["type_id"],
                    "quantity": row["quantity"],
                }
                for row in items
            ],
        }
    )
    return payload, amounts(items), {"left_out": left_out[:MOST_SHOWN]}


def _step(plan: dict) -> str:
    kind = plan["stages"][plan["stage"]]["kind"]
    return f"step {plan['stage'] + 1}, {kind}"


def _jobs(plan: dict) -> str:
    return "running" if plan["current"]["running"] else "not started"


def _refiner(plan: dict) -> str:
    refiner = plan["choice"]["refiner"]
    if not refiner:
        return "nobody picked"
    character = EveCharacter.objects.filter(character_id=refiner).first()
    return character.character_name if character else f"character {refiner}"


def _message(plan: dict) -> str:
    return "on" if plan["ping_on_discord"] else "off"


def _patched(user, plan: dict, args: dict):
    """(what a reader sees, after, payload, name) of a small change."""
    verb = args["action"]
    if verb == "go_to_step":
        step, stages = number(args, "step", verb), plan["stages"]
        if step > len(stages):
            raise misfit(f"The plan has {len(stages)} steps, not {step}.")
        return (
            _step,
            _step({**plan, "stage": step - 1}),
            PatchSavedPlanSchema(stage=step - 1),
            "where you are",
        )
    if verb == "pick_refiner":
        refiner = number(args, "refiner", verb)
        picked = pick_refiner(user, own_refiners(user), refiner)
        if picked is None or picked.character.character_id != refiner:
            raise SiteRefused("They can't refine this. Pick someone else")
        return (
            _refiner,
            picked.character.character_name,
            PatchSavedPlanSchema(refiner=refiner),
            "who refines",
        )
    if verb == "message_when_ready":
        switch = _switch(args, verb)
        return (
            _message,
            "on" if switch else "off",
            PatchSavedPlanSchema(ping_on_discord=switch),
            "the Discord message when jobs are ready",
        )
    started = verb == "jobs_started"
    return (
        _jobs,
        "running" if started else "not started",
        PatchSavedPlanSchema(jobs_started=started),
        f"the jobs of {_step(plan)}",
    )


def _plan_change(user, args: dict) -> Plan:
    verb = args["action"]
    plan_id = number(args, "plan_id", verb)

    def read() -> dict:
        return site_calls.call(user, get_saved_plan, plan_id=plan_id)

    plan = read()
    about = {}
    if verb == "change_items":
        seen, name, function = _items_of, "what it makes", put_saved_plan
        payload, after, about = _changed_items(plan, args)
    else:
        function = patch_saved_plan
        seen, after, payload, name = _patched(user, plan, args)
        if verb == "go_to_step" and plan["current"]["running"]:
            about = {"note": "Its running jobs stop counting for this step."}
    return Plan(
        target=f"Build plan {plan_id}, {name}",
        before=seen(plan),
        after=after,
        save=lambda: site_calls.call(
            user, function, plan_id=plan_id, payload=payload
        ),
        now=lambda: seen(read()),
        about=about,
        old={
            "choice": plan["choice"],
            "stage": plan["stage"],
            "running": plan["current"]["running"],
            "ping_on_discord": plan["ping_on_discord"],
        },
    )


def _plan_stock(user, args: dict) -> Plan:
    from_characters = "what your characters have"

    def saved() -> list[dict]:
        return site_calls.call(user, get_stock)["lines"]

    if args["action"] == "paste_stock":
        lines, unknown = read_paste(args, "paste_stock")
        paste = args["paste"]
    else:
        lines, unknown, paste = [], [], ""
    before = saved()
    return Plan(
        target="The stock the build planner counts",
        before=pasted_list(before, from_characters),
        after=pasted_list(lines, from_characters),
        save=lambda: site_calls.call(
            user, put_stock, payload=BuildListRequestSchema(paste=paste)
        ),
        now=lambda: pasted_list(saved(), from_characters),
        about={
            "items": lines[:MOST_SHOWN],
            "not_recognised": unknown[:MOST_SHOWN],
        },
        old={"lines": before},
    )


def _plan_refining(user, args: dict) -> Plan:
    verb = args["action"]
    who = own_character(user, args, verb)
    switch = _switch(args, verb)

    def now() -> str:
        listed = RefiningHelper.objects.filter(
            user=user, character=who
        ).exists()
        return "listed" if listed else "not listed"

    before = now()
    return Plan(
        target=f"{who.character_name} in the list of members who refine for "
        "others",
        before=before,
        after="listed" if switch else "not listed",
        save=lambda: site_calls.call(
            user,
            put_refining_help,
            character_id=who.character_id,
            payload=RefiningHelpRequestSchema(helps_others=switch),
        ),
        now=now,
        old={"listed": before == "listed"},
    )


def _plan_build(user, args: dict) -> Plan:
    verb = args["action"]
    if verb == "save_plan":
        return _plan_new(user, args)
    if verb in ("paste_stock", "use_characters_stock"):
        return _plan_stock(user, args)
    if verb == "refine_for_others":
        return _plan_refining(user, args)
    return _plan_change(user, args)


COUNT = {"type": "integer", "minimum": 1, "maximum": 2**31 - 1}

WORK_TOOLS = (
    ChangeTool(
        "take_industry_work",
        AgentArea.INDUSTRY,
        "Take work on an industry order for one of the pilot's characters, "
        "or hand an offer back: build part of a line, supply minerals, "
        "planetary goods or blueprints, or put in LP. A job taken can't be "
        "handed back, and no tool marks one delivered.",
        {
            "action": choice_of(
                "supply replaces the list this character supplies now.",
                WORK_ACTIONS,
            ),
            "order_id": whole_id("The order, from list_industry_orders."),
            "character": text("The pilot's character, by name or id."),
            "item": text("For take_job: the item on the order, by name."),
            "quantity": {
                **COUNT,
                "description": "For take_job: how many more to take. For "
                "offer_lp: how much LP in all.",
            },
            "has_blueprints": {
                "type": "boolean",
                "description": "For take_job: the pilot has the blueprints.",
            },
            "supplies": choice_of(
                "For supply and stop_supplying: of what.", SUPPLIES
            ),
            "items": text(
                "For supply: every item they supply, by name, with commas "
                "between.",
                1000,
            ),
            "lp": text("For the LP actions: the LP corporation, by name."),
        },
        ("action", "order_id", "character"),
        "action",
        WORK_ACTIONS,
        _plan_work,
        ("action", "order_id"),
    ),
    ChangeTool(
        "save_build_plan",
        AgentArea.INDUSTRY,
        "The pilot's own build plans, the stock the build planner counts, "
        "and whether a character refines for other members. get_product has "
        "the plans and the stock. Finishing or deleting a plan is for the "
        "pilot, on the site.",
        {
            "action": choice_of("What to do.", BUILD_ACTIONS),
            "plan_id": whole_id(
                "The plan, from get_product's my_plans. Not for save_plan, "
                "the stock or refine_for_others."
            ),
            "paste": text(
                "For save_plan and change_items: what to build, one item a "
                "line with its amount, ten at most. For paste_stock: what "
                "the pilot has, as copied from the game.",
                20_000,
            ),
            "location": text(
                "For save_plan: where to build, a key from "
                "list_industry_facilities. The best location without it.",
                64,
            ),
            "step": {
                **COUNT,
                "description": "For go_to_step: the first step is 1.",
            },
            "refiner": whole_id(
                "For pick_refiner: the character id of the pilot's own "
                "character, or of a member who refines for others."
            ),
            "character": text(
                "For refine_for_others: the pilot's character, by name or "
                "id."
            ),
            "switch": choice_of(
                "For message_when_ready and refine_for_others.", ON_OFF
            ),
        },
        ("action",),
        "action",
        BUILD_ACTIONS,
        _plan_build,
        ("action", "plan_id"),
    ),
)
