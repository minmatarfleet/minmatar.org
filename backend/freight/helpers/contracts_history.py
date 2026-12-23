"""One page of finished freight contracts, and the search over all of them."""

from eveonline.models import EveCharacter
from freight.helpers.contract_display import (
    completed_by_display,
    display_character,
    freight_corp_display_name,
    resolve_characters,
    resolve_location_names,
)
from freight.helpers.permissions import can_view_all_contracts
from freight.models import FreightContract, freight_corporation_id

SEARCH_FIELDS = (
    "pk",
    "issuer_id",
    "issuer_name",
    "acceptor_id",
    "start_location_id",
    "end_location_id",
    "volume",
    "date_issued",
)


def _name(character: EveCharacter | None) -> str:
    return character.character_name or "" if character else ""


def _search_texts(contracts, *, with_route: bool):
    """Each contract's id and what its History row shows, in lower case.

    Only what the viewer's row can show: a search that matched a hidden route
    would give it away. Names are looked up once per pilot and place, so the
    number of queries doesn't grow with the contracts.
    """
    rows = list(contracts.values_list(*SEARCH_FIELDS, named=True))
    characters = resolve_characters(
        {row.issuer_id for row in rows}
        | {row.acceptor_id for row in rows if row.acceptor_id}
    )
    issuers = {
        character_id: _name(display_character(character))
        for character_id, character in characters.items()
    }
    haulers = {
        character_id: _name(completed_by_display(characters.get(character_id)))
        for character_id in {row.acceptor_id for row in rows}
    }
    freight_corporation = freight_corporation_id()
    if freight_corporation in haulers:
        haulers[freight_corporation] = freight_corp_display_name()
    places = {}
    if with_route:
        places = resolve_location_names(
            {
                int(location_id)
                for row in rows
                for location_id in (row.start_location_id, row.end_location_id)
                if location_id
            }
        )

    for row in rows:
        issued, volume = row.date_issued, int(row.volume or 0)
        yield row.pk, " ".join(
            (
                f"{issued:%b} {issued.day}, {issued.year}" if issued else "",
                # The EVE name shows only for an issuer not on the site.
                issuers.get(row.issuer_id, row.issuer_name or ""),
                haulers.get(row.acceptor_id, ""),
                places.get(row.start_location_id, ""),
                places.get(row.end_location_id, ""),
                f"{volume:,} {volume}",
            )
        ).lower()


def contracts_history_page(
    user, *, query: str = "", limit: int, offset: int
) -> tuple[list[FreightContract], int]:
    """Finished contracts, newest delivery first, and how many there are.

    ``query`` keeps the contracts whose row has it as typed or, when none
    does, every one of its words.
    """
    contracts = (
        FreightContract.objects.visible_to(user)
        .finished()
        # Nobody to show: the row has no creator.
        .exclude(issuer_id=0)
        .order_by("-date_completed", "-contract_id")
    )
    words = query.lower().split()
    if not words:
        return list(contracts[offset : offset + limit]), contracts.count()

    texts = list(
        _search_texts(contracts, with_route=can_view_all_contracts(user))
    )
    # The words as typed first, so "dec 1, 2026" isn't also Dec 11 and 21.
    phrase = " ".join(words)
    matches = [pk for pk, text in texts if phrase in text] or [
        pk for pk, text in texts if all(word in text for word in words)
    ]
    page = matches[offset : offset + limit]
    found = FreightContract.objects.in_bulk(page)
    return [found[pk] for pk in page if pk in found], len(matches)
