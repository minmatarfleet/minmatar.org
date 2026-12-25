from datetime import date, datetime
from typing import Literal

from ninja import Schema
from pydantic import Field

from idle_assets.helpers.overview import Reason


class AssetPlace(Schema):
    location_id: int
    # All null for a structure we can't read.
    system_name: str | None
    station: str | None


class AssetKindName(Schema):
    type_id: int
    type_name: str


class AssetKind(AssetKindName):
    count: int


class AssetToBring(AssetKind):
    character_id: int
    character_name: str
    from_system_id: int
    from_system: str
    to_location_id: int
    to_system_id: int | None
    to_system: str
    is_capital: bool
    # Packaged, for the freight calculator.
    m3: int
    worth: int
    last_used: date | None


class NeededAsset(Schema):
    type_id: int
    type_name: str
    have: int
    need: int
    isk: int


class NeededAssetsContract(Schema):
    """An item exchange that sells items to whoever ordered them."""

    character_id: int
    character_name: str
    buyer_id: int
    buyer_name: str
    # As in the EVE client.
    station: str
    items: list[AssetKind]
    isk: int


class AssetOfferShip(AssetKind):
    # What the buyer pays for all of them.
    isk: int


class AssetOffer(Schema):
    """A freighter pilot's offer for the ships in one place."""

    offer_id: int
    buyer_id: int
    buyer_name: str
    percent: int
    until: date
    isk: int
    ships: list[AssetOfferShip]


class AssetSaleContract(Schema):
    """What one character contracts to the buyer, in game."""

    character_id: int
    character_name: str
    buyer_id: int
    buyer_name: str
    station: str
    isk: int
    ships: list[AssetKind]
    ready: bool


class AssetHangar(Schema):
    """A place where somebody buys the pilot's idle ships."""

    place: AssetPlace
    kinds: list[AssetKind]
    ships: int
    worth: int
    offer: AssetOffer | None
    # Said yes: what is left to contract, or waits for the buyer.
    sale: list[AssetSaleContract]


class AssetAskRow(Schema):
    """Somebody asks the pilot for this."""

    id: int
    kind: Literal["ship", "item"]
    type_id: int
    type_name: str
    count: int
    from_system: str | None
    # Null when it is somewhere the pilot may not know about.
    to_system: str | None
    note: str
    asked_by_id: int
    asked_by: str


class IdleAssetsResponse(Schema):
    # Whether the site has read any of the pilot's assets lately.
    assets_seen: bool
    private: bool
    # How many organizers see the alliance's assets.
    organizers: int
    asks: list[AssetAskRow]
    bring: list[AssetToBring]
    items: list[NeededAsset]
    item_contracts: list[NeededAssetsContract]
    # Said yes to a freighter pilot, for ships that aren't under `hangars`.
    sales: list[AssetSaleContract]
    hangars: list[AssetHangar]


class AssetsPrivacyRequest(Schema):
    private: bool


class AssetsPrivacyResponse(Schema):
    private: bool


# Other pilots' assets --------------------------------------------------------


class AssetsAccessResponse(Schema):
    """Which tabs the viewer has besides their own."""

    corporation: bool
    alliance: bool
    settings: bool
    exports: bool


class AssetStaging(Schema):
    location_id: int
    name: str


class AssetPilot(Schema):
    """One pilot's pile of one kind in one place. The first three are what an
    ask sends back."""

    user_id: int
    type_id: int
    location_id: int
    pilot_id: int
    pilot_name: str
    type_name: str
    count: int
    # Null for a structure we can't read.
    system_name: str | None
    # Null when no fleet or killmail has it, and for items.
    last_used: date | None
    # Null when nobody asked lately, "" while there is no answer.
    answer: Literal["", "moving", "selling", "keeping"] | None


class AssetReasonRow(Schema):
    """How many ships are idle for this reason."""

    reason: Reason
    ships: int
    worth: int


class AssetsCharacter(Schema):
    """One of the pilot's own that has no ships, or that we can't read."""

    character_id: int
    character_name: str
    corporation_name: str
    # Whether we could read its assets lately.
    is_read: bool
    has_ships: bool


class AssetGroup(Schema):
    """One line of the list: a corporation, pilot, character, place or kind of
    ship, with what is in it."""

    # What `/ships` takes to open it.
    key: int
    name: str
    # A place's station, or a ship's class.
    detail: str
    # Whose portrait it is: the pilot's main, or the character.
    character_id: int | None
    # Null unless everything in it is one corporation's.
    corporation_id: int | None
    corporation_name: str
    # Only for a character that isn't its pilot's main.
    main_name: str | None
    ships: int
    worth: int
    pilots: int
    characters: int
    best: list[AssetKindName]


class AssetsOverviewResponse(Schema):
    # Of everything on the tab, whatever is picked.
    ships: int
    worth: int
    pilots: int
    corporations: int
    characters: int
    # Set when the list is one corporation's.
    corporation_id: int | None
    corporation_name: str
    reasons: list[AssetReasonRow]
    # What was picked, the dearest first.
    groups: list[AssetGroup]
    # How many groups come after these.
    more: int
    # The last two only on the pilot's own. The oldest reading, null for none.
    read_at: datetime | None
    others: list[AssetsCharacter]


class AssetShipRow(Schema):
    """What one character has of one kind of ship in one place."""

    type_id: int
    type_name: str
    group_name: str
    count: int
    worth: int
    place: AssetPlace
    in_asset_safety: bool
    # Null when it isn't idle.
    reason: Reason | None
    # Null when no fleet or killmail has it.
    last_used: date | None
    character_id: int
    character_name: str
    corporation_id: int
    corporation_name: str
    pilot_id: int
    pilot_name: str


class AssetShipsResponse(Schema):
    ships: list[AssetShipRow]
    # How many rows are left out.
    more: int
    # Idle ships somebody can be asked to bring. 0 on the pilot's own.
    askable: int


class ShipsToAskResponse(Schema):
    pilots: list[AssetPilot]
    # How many are left out: one ask holds no more than these.
    more: int
    # Where a ship can be asked to.
    stagings: list[AssetStaging]


class NeededItemRow(Schema):
    type_id: int
    type_name: str
    need: int
    have: int
    worth: int


class NeededItemsResponse(Schema):
    items: list[NeededItemRow]


class AssetPileKey(Schema):
    user_id: int
    type_id: int
    location_id: int


class AssetAskRequest(Schema):
    kind: Literal["ship", "item"]
    pilots: list[AssetPileKey] = Field(min_length=1, max_length=60)
    # Null for items.
    to_location_id: int | None = None
    note: str = Field(default="", max_length=200)


class AssetAskResponse(Schema):
    asked: int
    skipped: int


class AssetAskAnswerRequest(Schema):
    answer: Literal["moving", "selling", "keeping"]


class AssetOrganizerRow(Schema):
    user_id: int
    pilot_id: int
    pilot_name: str


class AssetOrganizerRequest(Schema):
    pilot_name: str = Field(min_length=1, max_length=100)


class ExportStation(Schema):
    """What a station holds in total: rounded, five pilots or more."""

    location_id: int
    system_name: str
    security: float | None
    station: str
    pilots: int
    m3: int
    worth: int


class ExportOfferSummary(Schema):
    offer_id: int
    system_name: str
    station: str
    percent: int
    until: date
    is_open: bool
    # In fives, 0 for fewer.
    asked: int
    selling: int


class ExportsResponse(Schema):
    stations: list[ExportStation]
    offers: list[ExportOfferSummary]
    # Percent of the sale in Jita, for the sum on the offer.
    sales_tax: float


class ExportOfferRequest(Schema):
    location_id: int
    percent: int = Field(ge=50, le=100)
    budget: int = Field(ge=10_000_000, le=1_000_000_000_000)


class ExportOfferCreated(Schema):
    offer_id: int


class ExportSeller(Schema):
    pilot_id: int
    pilot_name: str
    ships: int
    m3: int
    isk: int
    state: Literal["said_yes", "ready", "bought"]


class ExportOfferResponse(ExportOfferSummary):
    budget: int
    # Of everything the pilots said yes to.
    pays: int
    m3: int
    makes: int
    sellers: list[ExportSeller]
    ships: list[AssetKind]


class ExportAcceptRequest(Schema):
    type_ids: list[int] = Field(min_length=1, max_length=500)
