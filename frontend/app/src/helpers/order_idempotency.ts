/**
 * The idempotency key the order form sends with a create (IND-3).
 *
 * A hash of the order (character, delivery, needed by, campaign, lines) and
 * the UTC minute it was submitted. A double tap, a second tab or a retried
 * POST of the same order inside that minute sends the same key, and the API
 * answers with the order it already made. The same pilot ordering the same
 * items again later sends a new key and gets a new order.
 */
import { createHash } from 'node:crypto'
import type { CreateOrderRequest } from '@dtypes/api.minmatar.org'

export function order_idempotency_key(order:Omit<CreateOrderRequest, 'idempotency_key'>, now:Date = new Date()):string {
    const items = [...order.items]
        .sort((a, b) => a.eve_type_id - b.eve_type_id)
        .map((item) => [item.eve_type_id, item.quantity, item.self_assign_maximum ?? null, item.price_basis ?? null, item.margin_percent ?? null, item.fit_eft ?? null])
    const fingerprint = JSON.stringify({
        minute: now.toISOString().slice(0, 16),
        character_id: order.character_id ?? null,
        location_id: order.location_id ?? null,
        contract_to: order.contract_to ?? '',
        needed_by: order.needed_by,
        campaign_id: order.campaign_id ?? null,
        items,
    })
    return createHash('sha256').update(fingerprint).digest('hex')
}
