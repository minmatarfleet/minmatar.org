from django.contrib import admin
from django.contrib.admin.views.main import PAGE_VAR, SEARCH_VAR
from django.db.models import Count
from django.urls import reverse
from django.utils.http import urlencode

from fittings.eft import item_quantities
from fittings.models import EveDoctrineFitting

from market.helpers.contract_admin import count_mismatched_contracts
from market.helpers.contract_stock import outstanding_stock_q
from market.helpers.expectations_changelist import (
    _format_doctrine_display,
    build_contract_expectations_changelist,
    build_fitting_expectations_changelist,
)
from market.helpers.qualification import (
    get_all_doctrine_fittings,
    get_doctrine_names_by_fitting_id,
    get_qualified_non_doctrine_sell_fittings,
)
from market.models import (
    EveMarketContract,
    EveMarketContractExpectation,
    EveMarketFittingExpectation,
)


def filter_fitting_expectation_rows(
    rows: list[dict],
    *,
    search: str = "",
    tag_filter: str = "",
    configured_filter: str = "",
) -> list[dict]:
    filtered = rows
    if search:
        needle = search.casefold()
        filtered = [
            row for row in filtered if needle in row["fitting_name"].casefold()
        ]
    if tag_filter:
        filtered = [
            row
            for row in filtered
            if tag_filter in row.get("fitting_tags", [])
        ]
    if configured_filter == "yes":
        filtered = [
            row for row in filtered if row.get("quantity") not in (None, 0)
        ]
    elif configured_filter == "no":
        filtered = [
            row for row in filtered if row.get("quantity") in (None, 0)
        ]
    return filtered


def _doctrine_filters_from_request(request) -> list[str]:
    if request is None:
        return []
    return [
        value.strip()
        for value in request.GET.getlist("doctrine")
        if value.strip()
    ]


def filter_contract_expectation_rows(
    rows: list[dict],
    *,
    search: str = "",
    doctrine_filters: list[str] | None = None,
) -> list[dict]:
    filtered = rows
    if search:
        needle = search.casefold()
        filtered = [
            row
            for row in filtered
            if needle in row["fitting_name"].casefold()
            or needle in row.get("doctrine_names", "").casefold()
        ]
    if doctrine_filters:
        doctrine_ids = {int(value) for value in doctrine_filters}
        filtered = [
            row
            for row in filtered
            if doctrine_ids.intersection(row.get("doctrine_ids", []))
        ]
    return filtered


def _checkbox_tracked_ids(
    post_data,
    *,
    prefix: str,
    allowed_ids: set[int] | None,
) -> set[int]:
    tracked_ids: set[int] = set()
    for key, raw_value in post_data.items():
        if not key.startswith(prefix):
            continue
        if raw_value in (None, "", "0", "false", "False", "off"):
            continue
        object_id = int(key.removeprefix(prefix))
        if allowed_ids is not None and object_id not in allowed_ids:
            continue
        tracked_ids.add(object_id)
    return tracked_ids


def _apply_fitting_track_set(
    location,
    model_class,
    *,
    ids_to_consider: set[int],
    tracked_ids: set[int],
) -> int:
    updated = 0
    for fitting_id in ids_to_consider:
        if fitting_id in tracked_ids:
            model_class.objects.get_or_create(
                location=location,
                fitting_id=fitting_id,
                defaults={"quantity": 1},
            )
            updated += 1
            continue
        deleted, _ = model_class.objects.filter(
            location=location,
            fitting_id=fitting_id,
        ).delete()
        if deleted:
            updated += 1
    return updated


def _save_fitting_track_legacy(
    location,
    post_data,
    model_class,
    *,
    allowed_ids: set[int] | None,
) -> int:
    updated = 0
    for key, raw_value in post_data.items():
        if not key.startswith("quantity_"):
            continue
        fitting_id = int(key.removeprefix("quantity_"))
        if allowed_ids is not None and fitting_id not in allowed_ids:
            continue
        should_track = raw_value not in (None, "") and int(raw_value) > 0
        if should_track:
            model_class.objects.get_or_create(
                location=location,
                fitting_id=fitting_id,
                defaults={"quantity": 1},
            )
            updated += 1
            continue
        deleted, _ = model_class.objects.filter(
            location=location,
            fitting_id=fitting_id,
        ).delete()
        if deleted:
            updated += 1
    return updated


def _save_fitting_track_expectations(
    location,
    post_data,
    model_class,
    *,
    allowed_ids: set[int] | None = None,
) -> int:
    """
    Track on/off for fittings via ``tracked_<fitting_id>`` checkboxes.

    When ``presence_tracking`` is set, every id in ``allowed_ids`` is
    created (qty=1) or deleted. Also accepts legacy ``quantity_<id>``
    (positive → track, ≤0 → untrack).
    """
    if post_data.get("presence_tracking"):
        tracked_ids = _checkbox_tracked_ids(
            post_data, prefix="tracked_", allowed_ids=allowed_ids
        )
        ids_to_consider = (
            allowed_ids if allowed_ids is not None else tracked_ids
        )
        return _apply_fitting_track_set(
            location,
            model_class,
            ids_to_consider=ids_to_consider,
            tracked_ids=tracked_ids,
        )
    return _save_fitting_track_legacy(
        location, post_data, model_class, allowed_ids=allowed_ids
    )


def save_fitting_expectation_quantities(
    location, post_data, allowed_ids: set[int] | None = None
) -> int:
    return _save_fitting_track_expectations(
        location,
        post_data,
        EveMarketFittingExpectation,
        allowed_ids=allowed_ids,
    )


def save_contract_expectation_quantities(
    location, post_data, allowed_ids: set[int] | None = None
) -> int:
    return _save_fitting_track_expectations(
        location,
        post_data,
        EveMarketContractExpectation,
        allowed_ids=allowed_ids,
    )


def build_fitting_expectation_rows(location) -> list[dict]:
    qualified_fittings = list(
        get_qualified_non_doctrine_sell_fittings(location).prefetch_related(
            "tags"
        )
    )
    expectations = {
        row.fitting_id: row
        for row in EveMarketFittingExpectation.objects.filter(
            location=location
        ).select_related("fitting")
    }

    rows = []
    for fitting in qualified_fittings:
        expectation = expectations.get(fitting.pk)
        rows.append(
            {
                "fitting_id": fitting.pk,
                "fitting_name": fitting.name,
                "ship_id": fitting.ship_id,
                "fitting_tags": fitting.tag_slugs(),
                "quantity": expectation.quantity if expectation else None,
                "item_count": len(item_quantities(fitting.eft_format)),
            }
        )
    return rows


def build_contract_expectation_rows(location) -> list[dict]:
    qualified_fittings = list(
        get_all_doctrine_fittings().prefetch_related("tags")
    )
    fitting_ids = [fitting.pk for fitting in qualified_fittings]
    doctrine_names_by_fitting = get_doctrine_names_by_fitting_id(fitting_ids)
    doctrine_ids_by_fitting: dict[int, list[int]] = {}
    if fitting_ids:
        placed = EveDoctrineFitting.objects.filter(
            fitting_id__in=fitting_ids,
            doctrine__deleted__isnull=True,
        )
        for fitting_id, doctrine_id in placed.values_list(
            "fitting_id", "doctrine_id"
        ).distinct():
            doctrine_ids_by_fitting.setdefault(fitting_id, []).append(
                doctrine_id
            )

    expectations = {
        row.fitting_id: row
        for row in EveMarketContractExpectation.objects.filter(
            location=location
        ).select_related("fitting")
    }
    outstanding_by_fitting = {
        row["fitting_id"]: row["c"]
        for row in EveMarketContract.objects.filter(
            outstanding_stock_q(),
            location=location,
        )
        .values("fitting_id")
        .annotate(c=Count("id"))
    }
    sold_by_fitting = {
        row["fitting_id"]: row["c"]
        for row in EveMarketContract.objects.filter(
            location=location, status="finished", fitting__isnull=False
        )
        .values("fitting_id")
        .annotate(c=Count("id"))
    }

    rows = []
    for fitting in qualified_fittings:
        expectation = expectations.get(fitting.pk)
        doctrine_names = doctrine_names_by_fitting.get(fitting.pk, [])
        doctrines_display, doctrines_tooltip, doctrines_names = (
            _format_doctrine_display(doctrine_names)
        )
        rows.append(
            {
                "fitting_id": fitting.pk,
                "fitting_name": fitting.name,
                "ship_id": fitting.ship_id,
                "fitting_tags": fitting.tag_slugs(),
                "doctrine_names": ", ".join(doctrine_names),
                "doctrine_names_list": doctrines_names,
                "doctrines_display": doctrines_display,
                "doctrines_tooltip": doctrines_tooltip,
                "doctrine_ids": doctrine_ids_by_fitting.get(fitting.pk, []),
                "quantity": expectation.quantity if expectation else None,
                "current": outstanding_by_fitting.get(fitting.pk, 0),
                "sold": sold_by_fitting.get(fitting.pk, 0),
            }
        )
    return rows


def _fitting_expectation_query_params(
    request, *, page: int | None = None
) -> dict:
    params = {}
    if request is None:
        return params
    search = (request.GET.get(SEARCH_VAR) or "").strip()
    if search:
        params[SEARCH_VAR] = search
    tag_filter = (request.GET.get("tag") or "").strip()
    if tag_filter:
        params["tag"] = tag_filter
    configured_filter = (request.GET.get("configured") or "").strip()
    if configured_filter:
        params["configured"] = configured_filter
    if page and page > 1:
        params[PAGE_VAR] = str(page)
    return params


def _expectation_query_params(
    request, *, page: int | None = None
) -> dict[str, str]:
    params = {}
    if request is None:
        return params
    search = (request.GET.get(SEARCH_VAR) or "").strip()
    if search:
        params[SEARCH_VAR] = search
    doctrine_filters = _doctrine_filters_from_request(request)
    if doctrine_filters:
        params["doctrine"] = doctrine_filters
    if page and page > 1:
        params[PAGE_VAR] = str(page)
    return params


def build_location_fitting_expectations_context(
    location, request=None
) -> dict:
    all_rows = build_fitting_expectation_rows(location)
    search = ""
    tag_filter = ""
    configured_filter = ""
    if request is not None:
        search = (request.GET.get(SEARCH_VAR) or "").strip()
        tag_filter = (request.GET.get("tag") or "").strip()
        configured_filter = (request.GET.get("configured") or "").strip()
    filtered_rows = filter_fitting_expectation_rows(
        all_rows,
        search=search,
        tag_filter=tag_filter,
        configured_filter=configured_filter,
    )
    model_admin = None
    cl = None
    if request is not None:
        cl = build_fitting_expectations_changelist(
            request,
            filtered_rows=filtered_rows,
            total_row_count=len(all_rows),
        )
        model_admin = cl.model_admin

    base_params = _fitting_expectation_query_params(
        request, page=cl.page_num if cl is not None else None
    )
    form_action = reverse(
        "admin:market_location_fitting_expectations",
        args=[location.pk],
    )
    form_action_query = urlencode(base_params, doseq=True)
    if form_action_query:
        form_action = f"{form_action}?{form_action_query}"

    opts = (
        model_admin.model._meta
        if model_admin is not None
        else EveMarketFittingExpectation._meta
    )

    return {
        "cl": cl,
        "opts": opts,
        "media": (
            model_admin.media
            if model_admin is not None
            else admin.ModelAdmin(
                EveMarketFittingExpectation, admin.site
            ).media
        ),
        "form_action": form_action,
        "total_row_count": len(all_rows),
        "filtered_row_count": len(filtered_rows),
        "help_text": (
            f"Showing {len(filtered_rows)} of {len(all_rows)} non-doctrine ship fits."
        ),
        "save_button_label": "Save tracking",
        "page_title": "Non-doctrine fittings for sale",
        "page_intro": (
            "Choose which non-doctrine ship fits should be present on the market "
            "at this location. Depth and restock are driven by sales volume."
        ),
        "page_help_bullets": [
            (
                "Track",
                "When checked, this fit's hull and modules are on the sell-order catalog.",
            ),
            (
                "Shared modules",
                "If several fits use the same module, one listing covers all of them.",
            ),
            (
                "Items in fit",
                "Number of unique items in that fit, including the hull.",
            ),
        ],
    }


def build_location_contract_expectations_context(
    location, request=None
) -> dict:
    all_rows = build_contract_expectation_rows(location)
    search = ""
    doctrine_filters: list[str] = []
    if request is not None:
        search = (request.GET.get(SEARCH_VAR) or "").strip()
        doctrine_filters = _doctrine_filters_from_request(request)
    filtered_rows = filter_contract_expectation_rows(
        all_rows,
        search=search,
        doctrine_filters=doctrine_filters,
    )
    model_admin = None
    cl = None
    if request is not None:
        cl = build_contract_expectations_changelist(
            request,
            filtered_rows=filtered_rows,
            total_row_count=len(all_rows),
        )
        model_admin = cl.model_admin

    base_params = _expectation_query_params(
        request, page=cl.page_num if cl is not None else None
    )
    form_action = reverse(
        "admin:market_location_contract_expectations",
        args=[location.pk],
    )
    form_action_query = urlencode(base_params, doseq=True)
    if form_action_query:
        form_action = f"{form_action}?{form_action_query}"

    opts = (
        model_admin.model._meta
        if model_admin is not None
        else EveMarketContractExpectation._meta
    )

    return {
        "cl": cl,
        "opts": opts,
        "media": (
            model_admin.media
            if model_admin is not None
            else admin.ModelAdmin(
                EveMarketContractExpectation, admin.site
            ).media
        ),
        "form_action": form_action,
        "total_row_count": len(all_rows),
        "filtered_row_count": len(filtered_rows),
        "help_text": (
            f"Showing {len(filtered_rows)} of {len(all_rows)} fleet ship fits."
        ),
        "save_button_label": "Save tracking",
        "page_title": "Doctrine fittings for sale",
        "page_intro": (
            "Choose which doctrine ships should have at least one outstanding "
            "contract at this location. Suggested sell-order items (ammo, refits) "
            "come from one fit's contents; restock depth uses sales volume."
        ),
        "mismatched_contracts_url": reverse(
            "admin:market_location_contracts",
            args=[location.pk],
        ),
        "mismatched_contract_count": count_mismatched_contracts(location),
    }
