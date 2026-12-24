from datetime import date
from typing import Literal

from ninja import Schema
from pydantic import Field


class AssetPlace(Schema):
    location_id: int
    # All null for a structure we can't read.
    system_name: str | None
    station: str | None


class AssetKind(Schema):
    type_id: int
    type_name: str
    count: int


class AssetCharacter(Schema):
    character_id: int
    character_name: str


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
    place: AssetPlace
    kinds: list[AssetKind]
    ships: int
    characters: list[AssetCharacter]
    worth: int
    in_asset_safety: bool
    # 0 outside asset safety.
    to_free: int
    # Only on the pilot's own idle ships.
    offer: AssetOffer | None = None
    # Said yes: what is left to contract, or waits for the buyer.
    sale: list[AssetSaleContract] = []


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
    # How many organizers see the alliance's idle assets.
    organizers: int
    asks: list[AssetAskRow]
    bring: list[AssetToBring]
    items: list[NeededAsset]
    item_contracts: list[NeededAssetsContract]
    # Said yes to a freighter pilot, for ships that aren't under `rest`.
    sales: list[AssetSaleContract]
    rest: list[AssetHangar]


class AllAssetsResponse(Schema):
    assets_seen: bool
    private: bool
    organizers: int
    hangars: list[AssetHangar]


class AssetsPrivacyRequest(Schema):
    private: bool


class AssetsPrivacyResponse(Schema):
    private: bool


# Other pilots' assets --------------------------------------------------------


class AssetsAccessResponse(Schema):
    """Which tabs the viewer has besides their own two."""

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
    # Null when they never flew it with us, and for items.
    last_flown: date | None
    # Null when nobody asked lately, "" while there is no answer.
    answer: Literal["", "moving", "selling", "keeping"] | None


class CapitalsPlace(Schema):
    place: AssetPlace
    dreadnoughts: int
    carriers: int
    force_auxiliaries: int
    # Always 0 for who may not see them.
    supers: int
    idle: int
    total: int


class IdleCapitalsResponse(Schema):
    idle: int
    total: int
    sees_supers: bool
    places: list[CapitalsPlace]
    # Where a ship can be asked to.
    stagings: list[AssetStaging]


class DoctrineShipRow(Schema):
    type_id: int
    type_name: str
    # One per staging, in the order of `stagings`.
    at: list[int]
    elsewhere: int


class FarDoctrineShipsResponse(Schema):
    far: int
    stagings: list[AssetStaging]
    ships: list[DoctrineShipRow]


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
