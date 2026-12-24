from ninja import Schema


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


class AssetHangar(Schema):
    place: AssetPlace
    kinds: list[AssetKind]
    ships: int
    characters: list[AssetCharacter]
    worth: int
    in_asset_safety: bool
    # 0 outside asset safety.
    to_free: int


class IdleAssetsResponse(Schema):
    # Whether the site has read any of the pilot's assets lately.
    assets_seen: bool
    private: bool
    bring: list[AssetToBring]
    items: list[NeededAsset]
    item_contracts: list[NeededAssetsContract]
    rest: list[AssetHangar]


class AllAssetsResponse(Schema):
    assets_seen: bool
    private: bool
    hangars: list[AssetHangar]


class AssetsPrivacyRequest(Schema):
    private: bool


class AssetsPrivacyResponse(Schema):
    private: bool
