import type {
    IndustryOrder,
    Product,
    ProductInsights,
    ProductListItem,
    ProductsMoved,
    Blueprint,
    IndustrySingleOrder,
    OrderAssignment,
    OrdersProfitSummary,
    OrderBlueprintCoordinator,
    OrderBlueprintCoordinatorEveType,
    OrderLpNeed,
    OrderFittings,
    OrderFittingsLine,
    OrderSupply,
    RootSingleItem,
    BuildPack,
    IndustryOrderCharacterStatistics,
    OrderCapabilities,
    OrderClaimCharacters,
    OrderDeliveryLocation,
    CreateOrderRequest,
    CreateOrderResponse,
    OrderLinePricing,
    OrderPatch,
    PlannerInvention,
    PlannerInventionInfo,
    BuildIdea,
    BuildImprovements,
    BuildList,
    BuildProfit,
    BuildProfitRequest,
    PastedStock,
    SavedPlan,
    SavedPlanPatch,
    SavedPlanSummary,
} from '@dtypes/api.minmatar.org'
import { query_string } from '@helpers/string'
import { api_request, api_response, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT =  `${import.meta.env.API_URL}/api/industry`

export async function get_order_capabilities(access_token: string) {
    const ENDPOINT = `${API_ENDPOINT}/orders/capabilities`

    return await api_request<OrderCapabilities>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching order capabilities',
    })
}

/** Where a new order can deliver: the staging first, then Industry delivery locations. */
export async function get_order_delivery_locations(access_token: string) {
    return await api_request<OrderDeliveryLocation[]>(`${API_ENDPOINT}/orders/delivery-locations`, {
        token: access_token,
        error: 'Error fetching delivery locations',
    })
}

/** The user's characters that can dock at an order's delivery location. */
export async function get_order_claim_characters(access_token: string, order_id: number) {
    return await api_request<OrderClaimCharacters>(`${API_ENDPOINT}/orders/${order_id}/claim-characters`, {
        token: access_token,
        error: 'Error fetching claim characters',
    })
}

export async function get_order_line_pricing(
    access_token: string,
    type_id: number,
    quantity: number,
) {
    const ENDPOINT = `${API_ENDPOINT}/orders/pricing?${query_string({ type_id, quantity })}`

    return await api_request<OrderLinePricing>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching order line pricing',
    })
}

export async function create_order(
    access_token: string,
    body: CreateOrderRequest,
) {
    const ENDPOINT = `${API_ENDPOINT}/orders`

    return await api_request<CreateOrderResponse>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: body,
        error: 'Error creating order',
    })
}

/** Every order. `location` is null when the viewer may not see where it delivers. */
export async function get_orders_with_location(access_token: ApiToken) {
    const ENDPOINT = `${API_ENDPOINT}/orders`

    return await api_request<IndustryOrder[]>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching industry orders',
    })
}

export async function get_orders_character_statistics() {
    const ENDPOINT = `${API_ENDPOINT}/orders/character-statistics`

    return await api_request<IndustryOrderCharacterStatistics[]>(ENDPOINT, {
        error: 'Error fetching industry order character statistics',
    })
}

export type OrdersProfitSummaryParams = {
    needed_by_from?: string
    needed_by_to?: string
    open_only?: boolean
    order_ids?: string | number[]
}

export async function get_orders_profit_summary(
    access_token: ApiToken,
    params: OrdersProfitSummaryParams = {},
): Promise<OrdersProfitSummary> {
    const raw: Record<string, string> = {}
    if (params.needed_by_from) raw.needed_by_from = params.needed_by_from
    if (params.needed_by_to) raw.needed_by_to = params.needed_by_to
    if (params.open_only !== undefined)
        raw.open_only = params.open_only ? 'true' : 'false'
    if (params.order_ids !== undefined) {
        raw.order_ids = Array.isArray(params.order_ids)
            ? params.order_ids.join(',')
            : String(params.order_ids)
    }

    const qs = query_string(raw)
    const ENDPOINT = `${API_ENDPOINT}/orders/profit-summary${qs ? `?${qs}` : ''}`

    return await api_request<OrdersProfitSummary>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching orders profit summary',
    })
}

export async function get_products() {
    const ENDPOINT = `${API_ENDPOINT}/products`

    return await api_request<ProductListItem[]>(ENDPOINT, {
        error: 'Error fetching products',
    })
}

export async function get_product_by_id(id:number) {
    const ENDPOINT = `${API_ENDPOINT}/products/${id}`

    return await api_request<Product>(ENDPOINT, {
        error: 'Error fetching products',
    })
}

export async function get_product_insights(access_token:string, id:number) {
    const ENDPOINT = `${API_ENDPOINT}/products/${id}/insights`

    return await api_request<ProductInsights>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching product insights',
    })
}

/** How much ISK every product moves in a month. Members only. */
export async function get_products_moved(access_token:string) {
    const ENDPOINT = `${API_ENDPOINT}/products/moved`

    return await api_request<ProductsMoved>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching products',
    })
}

/** Invention sources and decryptors for a T2/T3 product; null for anything else. */
export async function get_planner_invention(type_id: number) {
    const ENDPOINT = `${API_ENDPOINT}/planner/invention/${type_id}`

    return await api_request<PlannerInventionInfo | null>(ENDPOINT, {
        error: 'Error fetching invention info',
        allow: [404],
    })
}

// Query of GET /planner/invention/{type_id}/quote (a request, not a schema).
type PlannerInventionQuoteParams = {
    quantity: number
    facility_key: string
    decryptor: string
    source_type_id?: number | null
}

/** Cheapest way to invent a lot's copies at a freeport (same maths as the plan). */
export async function get_planner_invention_quote(type_id: number, params: PlannerInventionQuoteParams, headers?: Record<string, string>) {
    const ENDPOINT = `${API_ENDPOINT}/planner/invention/${type_id}/quote?${query_string({
        quantity: params.quantity,
        facility_key: params.facility_key,
        decryptor: params.decryptor,
        ...(params.source_type_id ? { source_type_id: params.source_type_id } : {}),
    })}`

    return await api_request<PlannerInvention>(ENDPOINT, {
        headers,
        error: 'Error fetching invention quote',
    })
}

/** What the items earn at every location that makes them all; null when nothing makes one of them. With a token, the pilot's own refining skills count. */
export async function get_build_profit(body: BuildProfitRequest, headers?: Record<string, string>, token?: ApiToken) {
    return await api_request<BuildProfit | null>(`${API_ENDPOINT}/planner/profit`, {
        method: 'POST',
        body,
        headers,
        token,
        error: 'Error fetching build profit',
        allow: [404],
    })
}

/** How the same request could earn more: a batch size that wastes less, and someone with better refining skills. */
export async function get_build_improvements(body: BuildProfitRequest, headers?: Record<string, string>, token?: ApiToken) {
    return await api_request<BuildImprovements>(`${API_ENDPOINT}/planner/improvements`, {
        method: 'POST',
        body,
        headers,
        token,
        error: 'Error fetching build improvements',
    })
}

/** Shows the pilot's character to members who need ore refined, or stops showing it. */
export async function set_refining_help(access_token: string, character_id: number, helps_others: boolean) {
    await api_response(`${API_ENDPOINT}/planner/refiners/${character_id}`, {
        method: 'PUT',
        token: access_token,
        body: { helps_others },
    })
}

/** Sends a member who refines for others the pilot's message on Discord. */
export async function ask_refiner(access_token: string, character_id: number, message: string) {
    await api_response(`${API_ENDPOINT}/planner/refiners/${character_id}/ask`, {
        method: 'POST',
        token: access_token,
        body: { message },
    })
}

/** The items of a pasted list that can be built, and the names left out. */
export async function read_build_list(paste: string, headers?: Record<string, string>) {
    return await api_request<BuildList>(`${API_ENDPOINT}/planner/build-list`, {
        method: 'POST',
        body: { paste },
        headers,
        error: 'Error reading the list',
    })
}

/** The stock the pilot pasted; without lines the planner counts what their characters have. */
export async function get_pasted_stock(access_token: string) {
    return await api_request<PastedStock>(`${API_ENDPOINT}/planner/stock`, {
        token: access_token,
        error: 'Error fetching your stock',
    })
}

/** Replaces the pasted stock; an empty paste goes back to what the characters have. */
export async function paste_stock(access_token: string, paste: string) {
    return await api_request<PastedStock>(`${API_ENDPOINT}/planner/stock`, {
        method: 'PUT',
        token: access_token,
        body: { paste },
        error: 'Error saving your stock',
    })
}

/** Ships selling at our staging market that are worth building; empty until the first are worked out. */
export async function get_build_ideas() {
    return await api_request<BuildIdea[]>(`${API_ENDPOINT}/planner/ideas`, {
        error: 'Error fetching build ideas',
    })
}

/** The pilot's own unfinished build plans, newest first. */
export async function get_saved_plans(access_token: string) {
    return await api_request<SavedPlanSummary[]>(`${API_ENDPOINT}/planner/saved-plans`, {
        token: access_token,
        error: 'Error fetching your plans',
    })
}

/** One plan with the stage it is at, or `stage`; null when it is finished, deleted or someone else's. */
export async function get_saved_plan(access_token: string, plan_id: number, stage: number | null = null) {
    return await api_request<SavedPlan | null>(`${API_ENDPOINT}/planner/saved-plans/${plan_id}${stage === null ? '' : `?${query_string({ stage })}`}`, {
        token: access_token,
        error: 'Error fetching your plan',
        allow: [404],
    })
}

/** Saves a build as a new plan, or puts it in the pilot's own plan `plan_id`. Answers with the plan's id. */
export async function save_plan(access_token: string, body: BuildProfitRequest, plan_id: number | null = null) {
    const { id } = await api_request<{ id: number }>(`${API_ENDPOINT}/planner/saved-plans${plan_id ? `/${plan_id}` : ''}`, {
        method: plan_id ? 'PUT' : 'POST',
        token: access_token,
        body,
        error: 'Error saving your plan',
    })
    return id
}

/** Moves a plan on: another stage, its jobs started, who refines, the Discord message, or finished. */
export async function change_saved_plan(access_token: string, plan_id: number, body: SavedPlanPatch) {
    return await api_request<SavedPlan>(`${API_ENDPOINT}/planner/saved-plans/${plan_id}`, {
        method: 'PATCH',
        token: access_token,
        body,
        error: 'Error changing your plan',
    })
}

export async function delete_saved_plan(access_token: string, plan_id: number) {
    await api_response(`${API_ENDPOINT}/planner/saved-plans/${plan_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function get_blueprints(query:string, is_copy:boolean = false, token?: ApiToken) {
    const ENDPOINT = `${API_ENDPOINT}/blueprints${is_copy ? '/copies/copies' : ''}?q=${query}`

    return await api_request<Blueprint[]>(ENDPOINT, {
        token,
        error: 'Error fetching blueprints',
    })
}

export async function post_order_item_assignment(
    access_token: string,
    order_id: number,
    order_item_id: number,
    body: { character_id: number; quantity: number; has_blueprints?: boolean },
) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/orderitems/${order_item_id}/assignments`

    return await api_request<any>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: {
            character_id: body.character_id,
            quantity: body.quantity,
            has_blueprints: body.has_blueprints ?? false,
        },
    })
}

export async function post_order_blueprint_coordinator(
    access_token: string,
    order_id: number,
    body: { character_id: number; eve_type_ids: number[] },
): Promise<OrderBlueprintCoordinator> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/blueprint-coordinators`

    return await api_request<OrderBlueprintCoordinator>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: body,
    })
}

export async function delete_order_blueprint_coordinator(
    access_token: string,
    order_id: number,
    coordinator_id: number,
): Promise<void> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/blueprint-coordinators/${coordinator_id}`

    await api_response(ENDPOINT, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function post_order_mineral_coordinator(
    access_token: string,
    order_id: number,
    body: { character_id: number; eve_type_ids: number[] },
): Promise<OrderBlueprintCoordinator> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/mineral-coordinators`

    return await api_request<OrderBlueprintCoordinator>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: body,
    })
}

export async function delete_order_mineral_coordinator(
    access_token: string,
    order_id: number,
    coordinator_id: number,
): Promise<void> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/mineral-coordinators/${coordinator_id}`

    await api_response(ENDPOINT, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function post_order_pi_coordinator(
    access_token: string,
    order_id: number,
    body: { character_id: number; eve_type_ids: number[] },
): Promise<OrderBlueprintCoordinator> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/pi-coordinators`

    return await api_request<OrderBlueprintCoordinator>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: body,
    })
}

export async function delete_order_pi_coordinator(
    access_token: string,
    order_id: number,
    coordinator_id: number,
): Promise<void> {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/pi-coordinators/${coordinator_id}`

    await api_response(ENDPOINT, {
        method: 'DELETE',
        token: access_token,
    })
}

/** Minerals and PI the order's ships need, and what buyback has of each. */
export async function get_order_supply(order_id: number) {
    return await api_request<OrderSupply>(`${API_ENDPOINT}/orders/${order_id}/supply`, {
        error: 'Error fetching order materials',
    })
}

/** Whether the pilot has the order's Fittings tab (#3891). */
export async function get_order_fittings_access(access_token: string, order_id: number) {
    return await api_request<{ available: boolean }>(`${API_ENDPOINT}/orders/${order_id}/fittings/access`, {
        token: access_token,
        error: 'Error fetching order fittings',
    })
}

/** The pilot's ships to fit on the order, and the purchase lists they made. */
export async function get_order_fittings(access_token: string, order_id: number) {
    return await api_request<OrderFittings>(`${API_ENDPOINT}/orders/${order_id}/fittings`, {
        token: access_token,
        error: 'Error fetching order fittings',
    })
}

/** Makes a fitting order the pilot buys from themselves. */
export async function make_order_purchase_list(access_token: string, order_id: number, lines: OrderFittingsLine[]) {
    return await api_request<{ id: number }>(`${API_ENDPOINT}/orders/${order_id}/fittings`, {
        method: 'POST',
        token: access_token,
        body: { lines },
    })
}

/** The LP its navy blueprints cost, by currency, and who offered how much. */
export async function get_order_lp_needs(order_id: number) {
    return await api_request<OrderLpNeed[]>(`${API_ENDPOINT}/orders/${order_id}/lp-needs`, {
        error: 'Error fetching order loyalty points',
    })
}

export async function post_order_lp_offer(
    access_token: string,
    order_id: number,
    body: { character_id: number, corporation_id: number, quantity: number },
): Promise<void> {
    await api_response(`${API_ENDPOINT}/orders/${order_id}/lp-offers`, {
        method: 'POST',
        token: access_token,
        body,
    })
}

export async function delete_order_lp_offer(access_token: string, order_id: number, offer_id: number): Promise<void> {
    await api_response(`${API_ENDPOINT}/orders/${order_id}/lp-offers/${offer_id}`, {
        method: 'DELETE',
        token: access_token,
    })
}

export async function get_order_by_id(access_token: ApiToken, order_id: number) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}`

    return await api_request<IndustrySingleOrder>(ENDPOINT, {
        token: access_token,
        error: 'Error fetching industry orders',
    })
}

export async function get_order_orderitems(order_id: number) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/orderitems`

    return await api_request<RootSingleItem[]>(ENDPOINT, {
        error: 'Error fetching order items',
    })
}

export async function get_order_item_build_packs(order_id: number, order_item_id: number) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/orderitems/${order_item_id}/build-packs`

    return await api_request<BuildPack[]>(ENDPOINT, {
        error: 'Error fetching order build packs',
    })
}

export async function get_order_material_options(order_id: number) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/material-options`

    return await api_request<{
        mineral_options: OrderBlueprintCoordinatorEveType[]
        pi_options: OrderBlueprintCoordinatorEveType[]
    }>(ENDPOINT, {
        error: 'Error fetching order material options',
    })
}

export interface PlannerFacilityFitting {
    name: string
    type_id: number
    effects: string[]
    job_class?: string | null
}

export interface PlannerFacilityStructure {
    role: string
    name: string
    kind: string
    type_id: number
    effects: string[]
    rigs: PlannerFacilityFitting[]
}

export interface PlannerFacility {
    key: string
    system_id: number
    system_name: string
    structures: PlannerFacilityStructure[]
    system_cost_bonus: number
    facility_tax: number
    scc_surcharge: number
    reprocessing: {
        structure_name: string
        structure_type_id: number
        rig_name: string
        rig_type_id: number
        facility_base_yield: number
        refine_rate: number
        facility_tax: number
        effects: string[]
    }
}

export interface PlannerFacilityDetail extends PlannerFacility {
    job_classes: {
        job_class: string
        structure_name: string
        structure_type_id: number
        rig_name: string
        rig_type_id: number
        role_me: number
        role_te: number
        rig_me: number
        rig_te: number
        structure_isk_bonus: number
        effects: string[]
    }[]
    cost_indices: {
        manufacturing: number
        reaction: number
    }
    indices_from_esi: boolean
}

export interface PlannerImportLine {
    name: string
    quantity: number
}

export interface PlannerCharacterSkills {
    character_id: number
    character_name: string
    reprocessing_level: number
    reprocessing_efficiency_level: number
    simple_ore_processing_level: number
    coherent_ore_processing_level: number
    ubiquitous_moon_ore_processing_level: number
    ore_processing_level: number
    implant_bonus: number
    implant_type_id: number | null
    implant_name: string | null
    use_reprocessing_implants: boolean
}

export interface PlannerOreRefineYield {
    ore_name: string
    skill_id: number
    skill_name: string
    skill_level: number
    refine_rate: number
}

export interface PlannerCompressedOre {
    refine_rate: number
    refine_rate_source: string
    reprocessing_tax: number
    materials_tsv: string
    import_lines: PlannerImportLine[]
    compression_covered?: string[]
    belt_ore_compressed?: Record<string, number>
    moon_ore_compressed?: Record<string, number>
    ice_compressed?: Record<string, number>
    mineral_imports?: Record<string, number>
    pi_other_imports?: Record<string, number>
    ice_imports?: Record<string, number>
    other_imports?: Record<string, number>
    expected_ice_products?: Record<string, number>
    character_skills: PlannerCharacterSkills | null
    ore_yields?: PlannerOreRefineYield[]
}

export interface PlannerPlanJob {
    product_type_id: number
    product_name: string
    activity_id: number
    job_class: string
    bucket: string
    runs: number
    facility: string
    duration_seconds: number
    job_cost_isk: number
}

export interface PlannerStockApplied {
    type_id: number
    name: string
    needed: number
    owned: number
    used: number
    remaining: number
}

export interface PlannerPlanRequest {
    product_type_id: number
    quantity: number
    blueprint_me?: number
    blueprint_te?: number
    facility_key: string
    build_fuel_blocks?: boolean
    exclude_type_ids?: number[]
    compressed?: boolean
    refine_rate?: number | null
    character_id?: number | null
    use_reprocessing_implants?: boolean
    stock_paste?: string | null
}

export interface PlannerCostLineItem {
    key: string
    label: string
    amount_isk: number
}

export interface PlannerCostBreakdown {
    materials_jita_sell_isk: number
    manufacturing_job_costs_isk: number
    reaction_job_costs_isk: number
    total_job_costs_isk: number
    facility_tax_isk: number
    scc_tax_isk: number
    reprocessing_tax_isk: number
    taxes_isk: number
    freight_isk: number
    freight_volume_m3: number
    freight_billable_m3: number
    freight_route_id: number | null
    freight_route_label: string | null
    grand_total_isk: number
    per_unit_isk: number
    output_quantity: number
    line_items: PlannerCostLineItem[]
}

export interface PlannerPlanResponse {
    product: { type_id: number; name: string; quantity: number }
    blueprint_me: number
    blueprint_te: number
    facility: string
    total_job_cost_isk: number
    jobs: PlannerPlanJob[]
    leaf_materials: { type_id: number; name: string; quantity: number }[]
    estimated_materials_buy_isk: number
    materials_tsv: string
    compressed_ore: PlannerCompressedOre | null
    cost_breakdown: PlannerCostBreakdown | null
    stock_applied?: PlannerStockApplied[]
    stock_unresolved?: string[]
}

export async function get_planner_facilities(access_token?: string) {
    const ENDPOINT = `${API_ENDPOINT}/planner/facilities`
    return await api_request<PlannerFacility[]>(ENDPOINT, {
        token: access_token,
    })
}

export interface PlannerRefineRate {
    facility_key: string
    refine_rate: number
    refine_rate_source: string
    character_skills: PlannerCharacterSkills | null
    ore_yields: PlannerOreRefineYield[]
}

export async function post_planner_refine_rate(
    access_token: string | undefined,
    body: {
        facility_key: string
        character_id?: number | null
        use_reprocessing_implants?: boolean
    },
) {
    const ENDPOINT = `${API_ENDPOINT}/planner/refine-rate`
    return await api_request<PlannerRefineRate>(ENDPOINT, {
        method: 'POST',
        token: access_token,
        body: {
            facility_key: body.facility_key,
            character_id: body.character_id ?? null,
            use_reprocessing_implants: body.use_reprocessing_implants ?? false,
        },
    })
}

/** Edit an order. Owners may only send `campaign_id`; managers may send any field. */
export async function patch_order(
    access_token: string,
    order_id: number,
    changes: OrderPatch,
) {
    return await api_request<{ id: number }>(`${API_ENDPOINT}/orders/${order_id}`, {
        method: 'PATCH',
        token: access_token,
        body: changes,
        error: 'Error updating order',
    })
}

export async function mark_assignment(
    access_token: string,
    order_id: number,
    order_item_id: number,
    assignment_id: number,
    delivered: boolean
) {
    const ENDPOINT = `${API_ENDPOINT}/orders/${order_id}/orderitems/${order_item_id}/assignments/${assignment_id}`

    return await api_request<OrderAssignment>(ENDPOINT, {
        method: 'PATCH',
        token: access_token,
        body: {
            delivered: delivered
        },
        error: 'Error marking assignment',
    })
}