"""Schemas for industry planner endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal, Optional

from ninja import Schema
from pydantic import Field

from app.limits import MAX_PASTE_CHARS

# Far above any real load; keeps the number inside what JSON clients hold.
MAX_FREIGHT_ISK = 10**15


class FacilityFittingPieceSchema(Schema):
    name: str
    type_id: int
    effects: List[str]
    job_class: Optional[str] = None
    # T1, T2 or Faction, from the scanned rig's name.
    tier: str = ""


class FacilityStructureSchema(Schema):
    role: str
    name: str
    kind: str
    type_id: int
    effects: List[str]
    rigs: List[FacilityFittingPieceSchema]
    # The reported location, and when its fit was last scanned (null: never,
    # so it costs with no rig bonuses).
    location_id: Optional[int] = None
    fitting_scanned_at: Optional[datetime] = None


class FacilityReprocessingSchema(Schema):
    # Empty when no reported structure in the system reprocesses.
    structure_name: str
    structure_type_id: int
    rig_name: str
    rig_type_id: int
    location_id: Optional[int] = None
    rig_tier: str = ""
    # Short rig name for the refine yield tooltip ("L Reprocessing Monitor I").
    rig_label: str = ""
    fitting_scanned_at: Optional[datetime] = None
    facility_base_yield: float
    refine_rate: float
    facility_tax: float
    facility_tax_assumed: bool = False
    effects: List[str]


class FacilitySummarySchema(Schema):
    key: str
    system_id: int
    system_name: str
    structures: List[FacilityStructureSchema]
    system_cost_bonus: float
    facility_tax: float
    # The structure has no tax set: facility_tax is the freeport default.
    facility_tax_assumed: bool = False
    scc_surcharge: float
    reprocessing: FacilityReprocessingSchema


class JobClassBonusSchema(Schema):
    job_class: str
    # Empty when no reported structure in the system runs this job class.
    structure_name: str
    structure_type_id: int
    rig_name: str
    rig_type_id: int
    location_id: Optional[int] = None
    rig_tier: str = ""
    role_me: float
    role_te: float
    rig_me: float
    rig_te: float
    structure_isk_bonus: float
    effects: List[str]


class CostIndicesSchema(Schema):
    manufacturing: float
    reaction: float
    # Science indices (invention + copying). Omitted where not looked up.
    invention: Optional[float] = None
    copying: Optional[float] = None


class FacilityDetailSchema(FacilitySummarySchema):
    job_classes: List[JobClassBonusSchema]
    cost_indices: CostIndicesSchema
    indices_from_esi: bool


class SystemIndustrySchema(Schema):
    system_id: int
    system_name: str
    facility_key: Optional[str] = None
    facility: Optional[FacilitySummarySchema] = None
    cost_indices: CostIndicesSchema
    indices_from_esi: bool


class PlanInventionSkillsSchema(Schema):
    science_1: int = 5
    science_2: int = 5
    encryption: int = 4


class PlanRequestSchema(Schema):
    product_type_id: int
    quantity: int = 1
    # Omit for product-aware defaults (10/20, or 0/0 for faction/navy hulls).
    blueprint_me: Optional[float] = None
    blueprint_te: Optional[float] = None
    facility_key: str = "amamake"
    build_fuel_blocks: bool = False
    # Intermediate product type ids to import instead of manufacturing/reacting.
    exclude_type_ids: Optional[List[int]] = None
    # True: every excluded part is bought, even when something below it is
    # built for another part. False keeps building it then.
    exclude_strictly: bool = False
    # Convert leaf BOM → compressed ore + freighter imports.
    compressed: bool = False
    # Manual refine yield override (fraction). Wins over character/facility.
    refine_rate: Optional[float] = None
    # Eve character_id whose stored skills drive refine rate (when compressed).
    # Omit for max skills (V). Implant is controlled separately.
    character_id: Optional[int] = None
    # The refinery's tax in percent, instead of the one it reported.
    refining_tax_percent: Optional[float] = Field(default=None, ge=0, le=50)
    # When true, apply RX implant bonus (character fitted, or RX-804 if max skills).
    use_reprocessing_implants: bool = False
    # ISK per LP for navy/faction BPC acquisition cost (omit to skip).
    isk_per_lp: Optional[float] = None
    # Optional EVE inventory / assets / Multibuy paste; subtracts from shopping list.
    stock_paste: Optional[str] = Field(
        default=None, max_length=MAX_PASTE_CHARS
    )
    # Cap each job at this many runs (blueprint copy limit). Omit for one job.
    # Materials and install cost are rounded per job, then summed.
    max_runs_per_job: Optional[int] = None
    # Split jobs that would run longer than this.
    max_job_hours: Optional[int] = Field(default=None, ge=1, le=720)
    # T2/T3 products only. "invent" (default) prices inventing the copy;
    # "supplied_bpc" builds from a copy you already have at bpc_me/bpc_te.
    # blueprint_me/te stay the BPOs for the rest of the tree.
    blueprint_source: Optional[str] = None
    # "auto" (cheapest per unit, default), "none", or a decryptor type id.
    decryptor: Optional[str] = None
    # Pick the T1 blueprint or relic grade to invent from (default cheapest).
    invention_source_type_id: Optional[int] = None
    bpc_me: Optional[float] = None
    bpc_te: Optional[float] = None
    invention_skills: Optional[PlanInventionSkillsSchema] = None
    # False leaves freight out of the plan, its steps and the profit.
    include_freight: bool = True
    # What you pay to ship the whole shopping list, instead of the alliance
    # route's rate.
    freight_isk: Optional[int] = Field(default=None, ge=0, le=MAX_FREIGHT_ISK)
    # Percent added to (or taken off) the product's Jita prices.
    price_adjust_percent: float = Field(default=0, ge=-100, le=1000)


class PlanProductSchema(Schema):
    type_id: int
    name: str
    quantity: int


class PlanMaterialSchema(Schema):
    type_id: int
    name: str
    quantity: int


class PlanJobSchema(Schema):
    product_type_id: int
    product_name: str
    activity_id: int
    job_class: str
    bucket: str
    runs: int
    # How the runs are split across blueprint copies. One job when uncapped.
    job_count: int = 1
    runs_per_job: int = 0
    remainder_runs: int = 0
    facility: str
    blueprint_me: float
    blueprint_te: float
    me_total: float
    te_multiplier: float
    duration_seconds: float
    eiv: float
    job_cost_isk: int
    materials: List[PlanMaterialSchema]


class PlanLeafMaterialSchema(Schema):
    type_id: int
    name: str
    quantity: int
    # Unit price the planner buys at (Jita sell, else Forge guide). The
    # name predates that; it used to be the CCP average price.
    average_price: float = 0.0
    estimated_buy_isk: float = 0.0


class PlanStockAppliedSchema(Schema):
    type_id: int
    name: str
    needed: int
    owned: int
    used: int
    remaining: int


class PlanImportLineSchema(Schema):
    name: str
    quantity: int


class PlanCharacterSkillsSchema(Schema):
    character_id: int
    character_name: str
    reprocessing_level: int
    reprocessing_efficiency_level: int
    simple_ore_processing_level: int
    coherent_ore_processing_level: int
    ubiquitous_moon_ore_processing_level: int
    ore_processing_level: int
    implant_bonus: float
    implant_type_id: Optional[int] = None
    implant_name: Optional[str] = None
    use_reprocessing_implants: bool


class OreRefineYieldSchema(Schema):
    ore_name: str
    skill_id: int
    skill_name: str
    skill_level: int
    refine_rate: float


class RefineRateRequestSchema(Schema):
    facility_key: str = "amamake"
    character_id: Optional[int] = None
    use_reprocessing_implants: bool = False
    refine_rate: Optional[float] = None


class RefineRateResponseSchema(Schema):
    facility_key: str
    refine_rate: float
    refine_rate_source: str
    character_skills: Optional[PlanCharacterSkillsSchema] = None
    ore_yields: List[OreRefineYieldSchema] = []


class PlanCompressedOreSchema(Schema):
    refine_rate: float
    refine_rate_source: str
    reprocessing_tax: float
    materials_tsv: str
    import_lines: List[PlanImportLineSchema]
    # Minerals/materials currently satisfied via compressed ore (allowlist).
    compression_covered: List[str] = []
    belt_ore_compressed: Dict[str, int]
    moon_ore_compressed: Dict[str, int]
    ice_compressed: Dict[str, int] = {}
    mineral_imports: Dict[str, int]
    pi_other_imports: Dict[str, int] = {}
    ice_imports: Dict[str, int] = {}
    other_imports: Dict[str, int] = {}
    expected_minerals: Dict[str, int]
    expected_ice_products: Dict[str, int] = {}
    mineral_delta: Dict[str, int]
    character_skills: Optional[PlanCharacterSkillsSchema] = None
    ore_yields: List[OreRefineYieldSchema] = []


class PlanCostLineItemSchema(Schema):
    key: str
    label: str
    amount_isk: int


class PlanInventionInputSchema(Schema):
    type_id: int
    name: str
    quantity_per_attempt: int
    unit_price: float
    # Expected use (fractional) vs whole attempts to buy for.
    expected_quantity: float
    buy_quantity: int


class PlanInventionOptionSchema(Schema):
    source_type_id: int
    source_name: str
    source_kind: str
    decryptor_type_id: Optional[int] = None
    decryptor_name: str
    chance: float
    runs_per_copy: int
    copy_me: int
    copy_te: int
    invention_per_unit_isk: float
    # Invention plus the root build job, per unit; the ranking key.
    per_unit_isk: float


class PlanInventionSchema(PlanInventionOptionSchema):
    kind: str
    units: int
    runs_needed: int
    copies_needed: float
    expected_attempts: float
    buy_attempts: int
    attempts_p90: int
    attempt_isk: float
    invention_materials_isk: float
    invention_job_costs_isk: float
    invention_isk: float
    science_seconds: float
    inputs: List[PlanInventionInputSchema]
    alternatives: List[PlanInventionOptionSchema]


class PlannerInventionSourceSchema(Schema):
    type_id: int
    name: str
    kind: str  # "t1_blueprint" | "relic"
    base_chance: float
    runs: int


class PlannerDecryptorSchema(Schema):
    type_id: int
    name: str
    probability_multiplier: float
    runs_modifier: int
    me_modifier: int
    te_modifier: int


class PlannerInventionInfoSchema(Schema):
    type_id: int
    name: str
    kind: str  # "T2" | "T3"
    sources: List[PlannerInventionSourceSchema]
    decryptors: List[PlannerDecryptorSchema]


class PlanCostBreakdownSchema(Schema):
    materials_jita_sell_isk: int
    manufacturing_job_costs_isk: int
    reaction_job_costs_isk: int
    total_job_costs_isk: int
    facility_tax_isk: int
    scc_tax_isk: int
    reprocessing_tax_isk: int
    taxes_isk: int
    freight_isk: int = 0
    # "alliance_route", "fixed" (your amount) or "off".
    freight_mode: str = "alliance_route"
    freight_volume_m3: float = 0.0
    freight_billable_m3: int = 0
    freight_route_id: Optional[int] = None
    freight_route_label: Optional[str] = None
    navy_bpc_isk: int = 0
    invention_isk: int = 0
    invention_materials_isk: int = 0
    invention_job_costs_isk: int = 0
    grand_total_isk: int
    per_unit_isk: float
    output_quantity: int
    line_items: List[PlanCostLineItemSchema]


class PlanNavyBpcSchema(Schema):
    offer_id: int
    corporation_id: int
    type_id: int
    lp_cost: int
    isk_cost: int
    quantity: int
    packs: int
    isk_per_lp: float
    total_isk: int


class PlanStepSavingSchema(Schema):
    """Build vs buy for one intermediate step, with its inputs bought."""

    type_id: int
    name: str
    # Units the parent jobs consume.
    quantity: int
    # Inputs at Jita sell + freight, plus install cost and taxes.
    build_isk: int
    # Jita sell + freight for ``quantity``; null when the step has no price.
    buy_isk: Optional[int] = None
    # buy_isk - build_isk: what building this step saves. Null without a price.
    saving_isk: Optional[int] = None


class PlanProfitSchema(Schema):
    """Selling the whole output in Jita at one side of the order book,
    against the plan's total cost. Before sales tax and broker fees."""

    side: str  # "sell" | "split" | "buy"
    # Jita price per unit. The rest is null when Jita has none.
    jita_price_isk: Optional[float] = None
    # After price_adjust_percent.
    unit_price_isk: Optional[float] = None
    revenue_isk: Optional[int] = None
    profit_isk: Optional[int] = None
    # Profit as a percent of revenue. Null when revenue is zero.
    margin_percent: Optional[float] = None


class PlanResponseSchema(Schema):
    product: PlanProductSchema
    blueprint_me: float
    blueprint_te: float
    # "bpo", "navy_bpc", "invent" or "supplied_bpc" for the root product.
    blueprint_source: str = "bpo"
    # Product-aware BPO defaults (percent) for the tree, so clients don't
    # repeat the navy rule: 10/20, or 0/0 for faction hulls.
    default_blueprint_me: float = 10.0
    default_blueprint_te: float = 20.0
    # ME/TE (percent) of the copy the root is built from, when it is one.
    root_blueprint_me: Optional[float] = None
    root_blueprint_te: Optional[float] = None
    root_runs_per_copy: Optional[int] = None
    facility: str
    system_id: int
    manufacturing_index: float
    reaction_index: float
    indices_from_esi: bool
    total_duration_seconds: float
    total_job_cost_isk: int
    bucket_durations: Dict[str, float]
    jobs: List[PlanJobSchema]
    leaf_materials: List[PlanLeafMaterialSchema]
    estimated_materials_buy_isk: float = 0.0
    materials_tsv: str = ""
    compressed_ore: Optional[PlanCompressedOreSchema] = None
    cost_breakdown: Optional[PlanCostBreakdownSchema] = None
    navy_bpc: Optional[PlanNavyBpcSchema] = None
    invention: Optional[PlanInventionSchema] = None
    stock_applied: List[PlanStockAppliedSchema] = []
    stock_unresolved: List[str] = []
    # Every intermediate the product can use, whether ticked or not.
    step_savings: List[PlanStepSavingSchema] = []
    # Jita sell, split and buy, in that order.
    profit: List[PlanProfitSchema] = []


MarketKey = Literal["staging", "jita", "jita_buy"]


class BuildMarketSchema(Schema):
    """Where the finished item sells, and how fast."""

    # Our staging market, a sell order in Jita, or Jita's buy orders.
    key: MarketKey
    # The staging market's system. Null: it sells in Jita.
    system_name: Optional[str] = None
    # Null when the item has no price.
    unit_price_isk: Optional[float] = None
    # Units sold there in the last four weeks. Null in Jita.
    sold: Optional[int] = None
    # Days to sell the batch at that pace. Null without recent sales.
    days_to_sell: Optional[int] = None
    # Already taken off every profit.
    fees_percent: float


class BuildMarketChoiceSchema(Schema):
    """What everything together earns at one market, at the picked location.
    Things our staging market doesn't trade count at their Jita price."""

    key: MarketKey
    # Null in Jita.
    system_name: Optional[str] = None
    # The market the rest of the answer counts with.
    picked: bool
    # Where these sell without a choice: `sell_in` "" picks it.
    usual: bool
    # False without a price there.
    can_sell: bool
    # Null with several items.
    unit_price_isk: Optional[float] = None
    days_to_sell: Optional[int] = None
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None


class BuildStructureSchema(Schema):
    name: str
    type_id: int
    location_id: Optional[int] = None


class BuildLocationSchema(Schema):
    """Profit of everything together when it is built in one system."""

    key: str
    system_name: str
    # ISK required: materials, jobs and tax, blueprint and freight together.
    cost_isk: int
    materials_isk: int
    jobs_and_tax_isk: int
    # Faction hulls: the LP and ISK their blueprint copies cost.
    blueprint_isk: int = 0
    # From Jita, plus the way back when the item sells in Jita.
    freight_isk: int
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None
    structures: List[BuildStructureSchema]
    # Things the plan needs that have no price, so they count as free.
    unpriced: List[str]
    # Compressed ore to refine there, by name, and the yield counted with.
    ore: Dict[str, int] = {}
    # Null when nothing is refined.
    refine_rate: Optional[float] = None
    # What the caller already has there of the materials, at what that costs
    # in Jita. Not part of cost_isk.
    stock_isk: int = 0


class BuildCopySchema(Schema):
    """One way to invent the item's blueprint copies."""

    # The tech 1 blueprint or relic.
    source_type_id: int
    # Null: no decryptor.
    decryptor_type_id: Optional[int] = None
    decryptor_name: str
    chance: float
    runs_per_copy: int


class BuildItemHereSchema(Schema):
    """One item's share at the picked location."""

    cost_isk: int
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None
    # The blueprint or copy it is built from, in percent.
    blueprint_me: int
    blueprint_te: int
    # That is the caller's own blueprint, or copies they have enough of.
    own_blueprint: bool = False
    # Null when nothing is invented.
    invention: Optional[BuildCopySchema] = None
    # Its parts that are built. Everything else is bought.
    build_type_ids: List[int]


class BuildItemSchema(Schema):
    type_id: int
    name: str
    is_ship: bool
    is_reaction: bool
    # Its blueprint copies come from invention (tech 2 and 3).
    is_invented: bool
    quantity: int
    # Units one run makes: the smallest sensible change in quantity.
    quantity_step: int
    # What sells in a month, when the quantity is more than that.
    month_quantity: Optional[int] = None
    market: BuildMarketSchema
    # Null when no location makes all the items.
    here: Optional[BuildItemHereSchema] = None


class BuildPartSchema(Schema):
    """A part of the plan at the picked location."""

    type_id: int
    name: str
    is_reaction: bool
    quantity: int
    build: bool
    # False when no structure there makes it, or when it has no price.
    can_build: bool
    can_buy: bool
    # What building saves over buying; below zero, buying is cheaper.
    saving_isk: Optional[int] = None
    margin_percent: Optional[float] = None


class BuildDecryptorSchema(BuildCopySchema):
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None


class BuildOwnCopiesSchema(Schema):
    me: int
    te: int


class BuildInventionSchema(Schema):
    type_id: int
    name: str
    # Best profit first.
    decryptors: List[BuildDecryptorSchema]
    # The caller's own copies. Null when they don't have enough.
    own_copies: Optional[BuildOwnCopiesSchema] = None


class BuildRefinerSchema(Schema):
    """What the batch earns when a character refines its ore."""

    character_id: int
    character_name: str
    refine_rate: float
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None


class BuildOwnRefinerSchema(BuildRefinerSchema):
    """One of the pilot's own characters, with what its yield comes from."""

    reprocessing_level: int
    reprocessing_efficiency_level: int
    simple_ore_processing_level: int
    ubiquitous_moon_ore_processing_level: int
    # 0.04 for an RX-804. 0 without a reprocessing implant.
    implant_bonus: float
    # Members see its name and yield, and can ask it to refine for them.
    helps_others: bool


class BuildHelperSchema(BuildRefinerSchema):
    # Compressed ore they would refine, by name: a better yield needs less.
    ore: Dict[str, int]


class BuildRefinersSchema(Schema):
    # Best yield first. A character whose skills we don't have isn't there.
    characters: List[BuildOwnRefinerSchema]
    # Members who offered, the best ten. Empty for anyone but a member.
    helpers: List[BuildHelperSchema]
    # Whether the pilot can offer and ask: members only.
    can_ask: bool


class BuildPickedRefinerSchema(Schema):
    character_id: int
    character_name: str
    # False for a member who offered to help.
    is_own: bool
    # 0 for a helper: members see their yield, not what it comes from.
    implant_bonus: float


class BuildSizeSchema(Schema):
    """The one item, made in another amount."""

    quantity: int
    # Left-over parts and reactions, at their Jita price.
    wasted_isk: int
    each_isk: int
    profit_isk: int
    margin_percent: Optional[float] = None


class BuildImprovementsSchema(Schema):
    # The amount asked for, the suggested one and a few around them, smallest
    # first. Empty without a better one.
    sizes: List[BuildSizeSchema]
    suggested: Optional[int] = None
    # What the batch earns more when a member with better skills refines.
    # Null when that isn't worth asking for.
    help_isk: Optional[int] = None


class BuildProfitSchema(Schema):
    items: List[BuildItemSchema]
    # The picked location's key. Null when none makes all the items.
    location: Optional[str] = None
    # Best profit first.
    locations: List[BuildLocationSchema]
    # The three ways to sell, compared. Empty without a location.
    markets: List[BuildMarketChoiceSchema]
    # Largest saving first.
    parts: List[BuildPartSchema]
    # Only when asked for.
    inventions: List[BuildInventionSchema]
    # Who refines the ore. Null counts with the best skills.
    refiner: Optional[BuildPickedRefinerSchema] = None
    # Only when asked for, and when there is ore to refine.
    refiners: Optional[BuildRefinersSchema] = None


class BuildItemChoiceSchema(Schema):
    type_id: int
    # Omit for a usual batch.
    quantity: Optional[int] = None
    # Invented items: "auto" (cheapest), "none" or a decryptor type id.
    decryptor: str = Field(default="auto", pattern=r"^(auto|none|\d{1,9})$")
    # The builder's own blueprint or copy, in percent. Set, nothing is
    # invented.
    me: Optional[int] = Field(default=None, ge=0, le=10)
    te: Optional[int] = Field(default=None, ge=0, le=20)
    # Without a decryptor, me or te: build from the caller's own blueprint
    # when they have one.
    use_own: bool = True


class BuildSettingsSchema(Schema):
    # "" sells where the item usually sells.
    sell_in: Literal["", "staging", "jita", "jita_buy"] = ""
    freight: bool = True
    # Buy compressed ore for the minerals.
    buy_ore: bool = True
    # Split jobs that would run longer.
    max_job_hours: Optional[int] = Field(default=None, ge=1, le=720)
    # What materials cost next to Jita sell: -5 is 5% under it.
    jita_percent: float = Field(default=0, ge=-50, le=100)
    # Omit for the tax the refinery reported.
    refining_tax_percent: Optional[float] = Field(default=None, ge=0, le=50)
    # Count what the caller has at the location as free.
    use_stock: bool = True


class BuildProfitRequestSchema(Schema):
    items: List[BuildItemChoiceSchema] = Field(min_length=1, max_length=50)
    settings: BuildSettingsSchema = BuildSettingsSchema()
    # Parts to build or to buy whatever is cheaper; buy wins.
    build: List[int] = Field(default=[], max_length=500)
    buy: List[int] = Field(default=[], max_length=500)
    # A facility key; the best location when it can't make the items.
    location: str = Field(default="", max_length=64)
    # The character that refines the ore: the caller's own, or a member who
    # refines for others. Omit for the caller's best one.
    refiner: Optional[int] = None
    with_inventions: bool = False
    with_refiners: bool = False


class RefiningHelpRequestSchema(Schema):
    helps_others: bool


class RefiningHelpSchema(Schema):
    character_id: int
    helps_others: bool


class AskRefinerRequestSchema(Schema):
    message: str = Field(min_length=1, max_length=1000)


class BuildListRequestSchema(Schema):
    paste: str = Field(max_length=MAX_PASTE_CHARS)


class BuildListItemSchema(Schema):
    type_id: int
    name: str
    quantity: int


class BuildListSchema(Schema):
    items: List[BuildListItemSchema]
    # Not recognised, not made by anything, or past the tenth.
    left_out: List[str]


class StockLineSchema(Schema):
    type_id: int
    name: str
    quantity: int


class PastedStockSchema(Schema):
    lines: List[StockLineSchema]
    # Names that weren't recognised.
    left_out: List[str]


class BuildIdeaSchema(Schema):
    type_id: int
    name: str
    profit_each_isk: int
    margin_percent: Optional[float] = None
    # Units sold in the last four weeks.
    sold: int
    market_name: str


class PlanItemSchema(Schema):
    type_id: int
    name: str
    is_ship: bool
    quantity: int
    # The staging market's system, or Jita.
    sells_in: str
    # Null for plans saved before pilots could choose.
    market: Optional[MarketKey] = None
    # At the pace of the last four weeks. Null without recent sales.
    days_to_sell: Optional[int] = None


class PlanStageSummarySchema(Schema):
    # Some plans have a kind twice: parts first, then what uses them.
    kind: Literal[
        "buy", "ship", "refine", "invent", "react", "build", "return", "sell"
    ]
    # Lines to buy, ores to refine, copies to invent or jobs to start.
    count: int


class SavedPlanSummarySchema(Schema):
    """A plan the caller is working through."""

    id: int
    items: List[PlanItemSchema]
    system_name: str
    cost_isk: int
    profit_isk: Optional[int] = None
    margin_percent: Optional[float] = None
    # The stage the pilot is at, an index into stages.
    stage: int
    stages: List[PlanStageSummarySchema]
    # When the stage's jobs are ready. Null while none are running.
    ready_at: Optional[datetime] = None


class PlanLineSchema(Schema):
    # Null when we don't know the type.
    type_id: Optional[int] = None
    name: str
    quantity: int


class PlanCopiesSchema(Schema):
    name: str
    # Invented copies, or null for ones to buy.
    copies: Optional[int] = None
    # Runs of a faction blueprint to get from an LP store.
    runs: Optional[int] = None


class PlanStageJobSchema(Schema):
    type_id: int
    name: str
    activity_id: int
    jobs: int
    # In each job.
    runs: int


class PlanShareSchema(Schema):
    """The jobs one character starts."""

    # Null when we know none of the pilot's characters that can.
    character_id: Optional[int] = None
    character_name: str
    job_count: int
    jobs: List[PlanStageJobSchema]


class PlanJobRunSchema(Schema):
    character_id: Optional[int] = None
    character_name: str
    jobs: int
    started_at: datetime
    ready_at: datetime


class PlanRunningSchema(Schema):
    started_at: datetime
    ready_at: datetime
    runs: List[PlanJobRunSchema]
    # Seen in EVE; false while it is our estimate.
    seen: bool = False


class PlanRefinerSchema(Schema):
    character_id: int
    character_name: str
    # Null when the location no longer has a refinery.
    refine_rate: Optional[float] = None


class PlanSellingSchema(Schema):
    type_id: int
    name: str
    quantity: int
    # Null: Jita.
    system_name: Optional[str] = None
    unit_price_isk: Optional[float] = None
    after_fees_isk: Optional[int] = None


class PlanStageSchema(Schema):
    """One stage. Each kind fills in its own fields."""

    kind: str
    # Its index in the plan's stages.
    number: int
    structures: List[BuildStructureSchema] = []
    # buy
    lines: List[PlanLineSchema] = []
    # buy: what the plan needs and the pilot already had when it was made
    stock: List[PlanLineSchema] = []
    # buy (faction blueprints) and invent
    copies: List[PlanCopiesSchema] = []
    # ship and return
    destination: Optional[str] = None
    volume_m3: int = 0
    collateral_isk: int = 0
    # Null where the alliance doesn't deliver.
    reward_isk: Optional[int] = None
    # refine
    ore: List[PlanLineSchema] = []
    refiners: List[PlanRefinerSchema] = []
    # Null counts with the best skills.
    refiner: Optional[PlanRefinerSchema] = None
    # Another member refines it.
    is_helper: bool = False
    # What the ore gives.
    minerals: List[PlanLineSchema] = []
    # What it gives too little of, for the jobs after it.
    short: List[PlanLineSchema] = []
    # invent, react and build
    shares: List[PlanShareSchema] = []
    # Null while the jobs aren't started.
    running: Optional[PlanRunningSchema] = None
    # sell
    selling: List[PlanSellingSchema] = []


class PlanChoiceSchema(Schema):
    """What the plan was made from, to open it in the planner."""

    items: List[BuildItemChoiceSchema]
    build: List[int]
    buy: List[int]
    location: str
    refiner: Optional[int] = None


class SavedPlanSchema(SavedPlanSummarySchema):
    # Until everything is built.
    seconds_left: int
    choice: PlanChoiceSchema
    ping_on_discord: bool
    # Taken off what everything sells for.
    fees_percent: float
    current: PlanStageSchema


class SavedPlanIdSchema(Schema):
    id: int


class PatchSavedPlanSchema(Schema):
    # Go to this stage, an index into the plan's stages.
    stage: Optional[int] = Field(default=None, ge=0)
    # Whether the jobs of the stage the plan is at are running.
    jobs_started: Optional[bool] = None
    # Eve character id of who refines.
    refiner: Optional[int] = None
    ping_on_discord: Optional[bool] = None
    # Done: the plan leaves the list.
    finished: bool = False
