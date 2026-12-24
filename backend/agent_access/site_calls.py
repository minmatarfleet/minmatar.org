"""Call one of the website's own endpoint functions as the signed-in pilot.

A pilot tool that reads or saves something the site already does calls the
site's function, so the pilot gets the same answer, and the same refusal,
as in the browser. Only the HTTP layer is left out: `oauth.authenticate`
has already checked who is calling.

`clean()` is what an answer goes through before an assistant sees it:

- private fleets and undisclosed campaigns are taken out, whatever the
  pilot may see on the site (#3850);
- text a person wrote is marked, so an assistant reads it as data;
- an answer too long for a chat is cut, and says so.
"""

from __future__ import annotations

import inspect
import json
import re
from functools import lru_cache

from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse
from ninja.errors import HttpError
from ninja.operation import ResponseObject
from ninja.responses import NinjaJSONEncoder

from battlereports.models import BattleReport
from campaigns.models import Campaign
from fleets.helpers.private_visibility import private_hidden_q
from fleets.models import EveFleet

MAX_ANSWER_CHARS = 60_000
NOT_FOUND = "Not found, or not something you may see on the site."

# Fields people fill in. Their text is wrapped as {WRITTEN: text}.
WRITTEN = "written_by_a_person"
WRITTEN_FIELDS = frozenset(
    {
        "about",
        "agenda",
        "answer",
        "answer_text",
        "answers",
        "application_note",
        "application_text",
        "bio",
        "biography",
        "body",
        "bring",
        "caption",
        "close_note",
        "closing",
        "commander_order_text",
        "comment",
        "comments",
        "content",
        "decision_message",
        "denial_reason",
        "description",
        "description_md",
        "detail",
        "executor_notes",
        "fleet_objective",
        "headline",
        "introduction",
        "message",
        "next_time",
        "note",
        "notes",
        "notice_md",
        "review_note",
        "notice_title",
        "objective",
        "outline",
        "phase_description",
        "phase_title",
        "prologue",
        "public_notes",
        "question",
        "raw",
        "reason",
        "requirements",
        "summary",
        "summary_line",
        "tagline",
        "target_note",
        "text",
        "title",
        "welcome_note",
        "went_well",
    }
)
# `clean()`'s key for a survey's answers, whose campaign_id is the survey's.
SURVEYS = "surveys"
# Never useful to an assistant, and better not repeated to one.
DROPPED_FIELDS = frozenset({"owner_hash"})
TOTAL_FIELDS = frozenset({"total", "count", "total_count"})

_FLEET_KEY = re.compile(r"(^|_)fleets?$")
_FLEET_LINK = re.compile(r"/fleets/(?:history/|upcoming/)?(\d+)")
_CAMPAIGN_LINK = re.compile(r"/campaigns/([A-Za-z0-9_-]+)")
_GONE = object()
# What stands where an undisclosed campaign's name was.
UNNAMED = "an undisclosed campaign"
MAX_TEXT_CHARS = 20_000


class SiteRefused(Exception):
    """The website said no, or had no such thing. Its words are the text."""


def operation_of(function):
    """The API operation this endpoint function answers."""
    return _operations()[inspect.unwrap(function)]


@lru_cache(maxsize=1)
def _operations() -> dict:
    """The API operation of every endpoint function.

    The operation's own function is the one to call: a router may wrap an
    endpoint in another check (fleets/router.py hides private fleets so).
    """
    # Imported here: app.urls imports this app's endpoints.
    from app.urls import api  # pylint: disable=import-outside-toplevel

    return {
        inspect.unwrap(operation.view_func): operation
        for _, router in api._routers  # pylint: disable=protected-access
        for view in router.path_operations.values()
        for operation in view.operations
    }


def site_request(user, method: str = "GET") -> HttpRequest:
    request = HttpRequest()
    request.method = method
    request.user = user
    request.auth = user
    # What only a person may do on the website refuses these.
    request.from_assistant = True
    return request


def _defaults(function) -> dict:
    """The function's own defaults, which Ninja may keep in a Query()."""
    found = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if parameter.default is not inspect.Parameter.empty:
            found[name] = getattr(
                parameter.default, "default", parameter.default
            )
    return found


def call(user, function, *, body: dict | None = None, **values):
    """What the website answers this pilot, as plain data. ``body`` is for
    an endpoint that reads the request's JSON itself."""
    operation = operation_of(function)
    request = site_request(user, operation.methods[0])
    if body is not None:
        request.content_type = "application/json"
        # pylint: disable-next=protected-access
        request._body = json.dumps(body).encode()
    try:
        result = operation.view_func(
            request, **{**_defaults(function), **values}
        )
    except HttpError as e:
        raise SiteRefused(str(e)) from e
    except Http404 as e:
        raise SiteRefused(NOT_FOUND) from e
    status, body = _as_sent(operation, request, result)
    if status >= 400:
        raise SiteRefused(_refusal(status, body))
    return body


def _as_sent(operation, request, result) -> tuple[int, object]:
    """(status, data) as the website's JSON has it: only the fields of the
    endpoint's response schema."""
    models = operation.response_models
    status = next(iter(models)) if len(models) == 1 else 200
    if isinstance(result, HttpResponse):
        return result.status_code, json.loads(result.content or b"null")
    if isinstance(result, tuple) and len(result) == 2:
        status, result = result
    model = models.get(status, models.get(Ellipsis))
    if model is None:
        return status, None
    if hasattr(model, "model_validate"):
        context = {"request": request, "response_status": status}
        result = model.model_validate(
            ResponseObject(result), context=context
        ).model_dump(
            by_alias=operation.by_alias,
            exclude_unset=operation.exclude_unset,
            exclude_defaults=operation.exclude_defaults,
            exclude_none=operation.exclude_none,
            context=context,
        )[
            "response"
        ]
    return status, json.loads(json.dumps(result, cls=NinjaJSONEncoder))


def _refusal(status: int, body) -> str:
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, str) and detail:
        return detail
    if status == 403:
        return "The site doesn't let you see or do this."
    return NOT_FOUND


# What an assistant is never told ----------------------------------------


def private_fleet(fleet_id) -> bool:
    return EveFleet.objects.filter(private_hidden_q(), pk=fleet_id).exists()


def undisclosed_campaign(name) -> bool:
    """Is this slug or public key an undisclosed campaign's?"""
    return Campaign.objects.filter(
        Q(slug=name) | Q(public_key=name), undisclosed=True
    ).exists()


def _fleet_ids(node, key: str):
    """The fleets this one object is about, not those inside it."""
    for name, value in node.items():
        if name in ("fleet_id", "eve_fleet_id") and isinstance(value, int):
            yield value
        elif isinstance(value, str):
            yield from (int(i) for i in _FLEET_LINK.findall(value))
    if _FLEET_KEY.search(key) and isinstance(node.get("id"), int):
        yield node["id"]


def _every_fleet_id(node, key: str):
    if isinstance(node, dict):
        yield from _fleet_ids(node, key)
        for name, value in node.items():
            yield from _every_fleet_id(value, name)
    elif isinstance(node, list):
        for item in node:
            yield from _every_fleet_id(item, key)


class _Cleaner:
    def __init__(self, data, key: str, without: tuple, written: tuple):
        self.without = DROPPED_FIELDS | set(without)
        self.written = WRITTEN_FIELDS | set(written)
        found = {i for i in _every_fleet_id(data, key) if i < 2**63}
        self.fleets = (
            set(
                EveFleet.objects.filter(
                    private_hidden_q(), pk__in=found
                ).values_list("pk", flat=True)
            )
            if found
            else set()
        )
        self.ids, self.slugs, names = set(), set(), []
        rows = Campaign.objects.filter(undisclosed=True).values_list(
            "id", "slug", "public_key", "name"
        )
        for pk, slug, public_key, name in rows:
            self.ids.add(pk)
            self.slugs |= {str(slug), str(public_key)}
            names.append(re.escape(name))
        self.names = re.compile("|".join(names), re.I) if names else None
        # The site opens a battle report for each big fight of a campaign.
        self.reports = (
            set(
                BattleReport.objects.filter(
                    campaign_battles__campaign__undisclosed=True
                ).values_list("slug", flat=True)
            )
            if names
            else set()
        )
        # A survey's campaign_id is the survey's own.
        self.refers = key != SURVEYS

    def hidden(self, node: dict, key: str) -> bool:
        """Is this object a private fleet's or an undisclosed campaign?"""
        if self.fleets and not self.fleets.isdisjoint(_fleet_ids(node, key)):
            return True
        return (
            node.get("undisclosed") is True
            or node.get("slug") in self.slugs
            or node.get("slug") in self.reports
            # A team's count of unanswered invites, private fleets included.
            or (node.get("rule") == "fleet_invite" and "waiting" in node)
        )

    def _unlinked(self, node: dict) -> dict:
        """A thing linked to an undisclosed campaign, without the link: the
        site shows it that way to pilots who may not see the campaign."""
        if self.refers and (
            node.get("campaign_id") in self.ids
            or node.get("campaign_slug") in self.slugs
        ):
            return {
                name: None if name.startswith("campaign") else value
                for name, value in node.items()
            }
        return node

    def _text(self, value: str, written: bool) -> str | None:
        if any(slug in self.slugs for slug in _CAMPAIGN_LINK.findall(value)):
            return None
        # Only in sentences: a campaign may be named after a region.
        if written and self.names:
            return self.names.sub(UNNAMED, value)
        return value

    def clean(self, node, key: str = ""):
        written = key in self.written
        if isinstance(node, str):
            return self._text(node, written)
        if isinstance(node, list):
            kept = [self.clean(item, key) for item in node]
            return [item for item in kept if item is not _GONE]
        if not isinstance(node, dict):
            return node
        if self.hidden(node, key):
            return _GONE
        out, lost = {}, False
        for name, value in self._unlinked(node).items():
            if name in self.without:
                continue
            cleaned = self.clean(value, name)
            if cleaned is _GONE:
                cleaned, lost = None, True
            elif isinstance(value, list) and len(cleaned) != len(value):
                lost = True
            if name in self.written and _is_text(cleaned):
                cleaned = {WRITTEN: cleaned}
            out[name] = cleaned
        if lost:
            # A total would still count what was taken out.
            for name in TOTAL_FIELDS & set(out):
                out[name] = None
        return out


def _is_text(value) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) for item in value)
    )


def clean(data, key: str = "", without: tuple = (), written: tuple = ()):
    """The answer an assistant may see. `key` says what the rows are when
    their own field names don't ("fleets"); `without` names fields to leave
    out, such as a count that includes private fleets; `written` names
    fields people fill in here that mean something else elsewhere."""
    cleaned = _Cleaner(data, key, without, written).clean(data, key)
    if cleaned is _GONE:
        raise SiteRefused(NOT_FOUND)
    return cleaned


# Fitting an answer into a chat ------------------------------------------


def _size(data) -> int:
    return len(json.dumps(data, ensure_ascii=False))


def _lists(node, path: str = ""):
    """Every list, as (path, list)."""
    if isinstance(node, list):
        yield path or "data", node
        for item in node:
            yield from _lists(item, path)
    elif isinstance(node, dict):
        for name, value in node.items():
            yield from _lists(value, f"{path}.{name}" if path else name)


def only_containing(data, text: str, skip: int):
    """Rows with this text, after the first `skip`, in the answer's main
    lists: the answer itself, or the lists directly in it."""
    needle = (text or "").strip().lower()

    def pick(rows: list) -> list:
        if needle:
            rows = [
                row
                for row in rows
                if needle in json.dumps(row, ensure_ascii=False).lower()
            ]
        return rows[skip:]

    if isinstance(data, list):
        return pick(data)
    if isinstance(data, dict):
        return {
            name: pick(value) if isinstance(value, list) else value
            for name, value in data.items()
        }
    return data


def _short_texts(node):
    """The same data with no text longer than MAX_TEXT_CHARS."""
    if isinstance(node, str) and len(node) > MAX_TEXT_CHARS:
        return f"{node[:MAX_TEXT_CHARS]} [cut: {len(node)} characters]"
    if isinstance(node, list):
        return [_short_texts(item) for item in node]
    if isinstance(node, dict):
        return {name: _short_texts(value) for name, value in node.items()}
    return node


def cut_to_fit(data, limit: int) -> tuple:
    """(data, notes): the longest lists shortened until it fits."""
    data = _short_texts(data)
    full = {}
    size = _size(data)
    while size > limit:
        lists = [(p, rows) for p, rows in _lists(data) if len(rows) > 1]
        if not lists:
            raise SiteRefused("The answer is too long. Ask for less of it.")
        path, rows = max(lists, key=lambda entry: _size(entry[1]))
        full.setdefault(id(rows), (path, rows, len(rows)))
        del rows[max(1, int(len(rows) * min(0.9, limit / size))) :]
        size = _size(data)
    return data, [
        f"{path}: only the first {len(rows)} of {had} are here."
        for path, rows, had in full.values()
    ]
