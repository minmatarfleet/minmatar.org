import type {
    IndustryOrder,
    OrderClaimCharacters,
    Producer,
} from '@dtypes/api.minmatar.org'
import type { OrderLocation, IndustryOrderUI } from '@dtypes/layout_components'
import {
    get_orders_with_location,
    get_blueprints,
    get_order_by_id,
    get_order_capabilities,
    get_order_claim_characters,
    get_order_orderitems,
} from '@helpers/api.minmatar.org/industry'
import type { ApiToken } from '@helpers/api.minmatar.org/client'

/**
 * Whether the signed-in pilot may place an order. Who may is set by the
 * order features, so the API answers; signed out or on error, no.
 */
export async function fetch_can_submit_order(auth_token: string | false | null | undefined): Promise<boolean> {
    if (!auth_token)
        return false
    try {
        return Boolean((await get_order_capabilities(auth_token)).can_submit)
    } catch {
        return false
    }
}

export async function fetch_orders_by_locations(access_token:ApiToken, no_location_label:string, history:boolean = false) {
    const api_orders = await get_orders_with_location(access_token)
    const orders = api_orders.filter(order => history ? order.fulfilled_at : !order.fulfilled_at)
    
    let orders_by_locations: Record<string, IndustryOrder[]> = {}
    let orders_locations:OrderLocation[] = []

    // Orders without a location, or with one this viewer may not see, share one group.
    orders.forEach(order => {
        const key = String(order.location?.location_id ?? 0)
        orders_by_locations[key] = [...(orders_by_locations[key] ?? []), order]
    })

    for (let location_id in orders_by_locations) {
        const location_orders = orders_by_locations[location_id]
        const location = location_orders[0].location

        orders_locations.push({
            location_id: location?.location_id ?? 0,
            location_name: location?.location_name ?? no_location_label,
            orders: location_orders.map(order => {
                return {
                    id: order.id,
                    public_short_code: order.public_short_code,
                    character_id: order.character_id,
                    character_name: order.character_name,
                    created_at: order.created_at,
                    fulfilled_at: order.fulfilled_at,
                    location: order.location,
                    needed_by: order.needed_by,
                    items: order.items,
                    assigned_to: order.assigned_to.map(character => {
                        return {
                            id: character.character_id,
                            name: character.character_name,
                        } as Producer
                    }),
                }
            }),
        })
    }

    return orders_locations
}

export async function fetch_blueprints(query:string, is_copy:boolean = false, token?: ApiToken) {
    let blueprints = await get_blueprints(query, is_copy, token)
    blueprints = blueprints.map(blueprint => {
        blueprint.location_flag = blueprint.location_flag.startsWith('CorpSAG') ? 'CorpSAG' : blueprint.location_flag
        return blueprint
    })

    return blueprints
}

export async function fetch_order_breakdown_grouped(order_id: number) {
    // Use orderitems only — full GET /orders/{id} runs BOM planning for
    // coordinator options and is far too slow for this partial.
    return await get_order_orderitems(order_id)
}

export async function fetch_order_by_id(access_token: ApiToken, order_id: number) {
    const order =  await get_order_by_id(access_token, order_id)
    const producers:Record<string, Producer> = {}

    order.items.map(character => {
        character.assignments.map(assignment => {
            if (!producers[assignment.character_id]) {
                producers[assignment.character_id] = {
                    id: assignment.character_id,
                    name: assignment.character_name,
                }
            }
        })
    })

    const assigned_to:Producer[] = []
    for (let i in producers)
        assigned_to.push(producers[i])

    return {
        id: order.id,
        public_short_code: order.public_short_code,
        character_id: order.character_id,
        character_name: order.character_name,
        created_at: order.created_at,
        fulfilled_at: order.fulfilled_at,
        location: order.location,
        needed_by: order.needed_by,
        items: order.items.map(item => ({
            eve_type_id: item.eve_type_id,
            eve_type_name: item.eve_type_name,
            quantity: item.quantity,
            target_unit_price: item.target_unit_price,
            estimated_profit_per_unit: item.estimated_profit_per_unit,
            fitting_included: Boolean(item.fitting),
        })),
        assigned_to: assigned_to,
    } as IndustryOrderUI
}
/** Who the user can claim with when the delivery location limits docking.
 * Null when signed out or when the lookup fails: claims then use the main,
 * and the API still refuses a character that can't dock. */
export async function fetch_claim_characters(
    access_token: string | false,
    order_id: number,
): Promise<OrderClaimCharacters | null> {
    if (!access_token) return null
    try {
        return await get_order_claim_characters(access_token, order_id)
    } catch {
        return null
    }
}
