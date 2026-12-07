/** Freight discount codes: reading the new-code form and wording a code's state. */
import type { FreightDiscountCodeCreate } from '@dtypes/api.minmatar.org'
import { form_text } from '@helpers/manage_forms'

/** The reasons the quote gives for a code that takes nothing off. */
export const FREIGHT_DISCOUNT_ERRORS = ['unknown', 'disabled', 'expired', 'wrong_route', 'alliance', 'rate_limited'] as const

/** Contract statuses the usage table has words for; others show as sent. */
export const FREIGHT_DISCOUNT_CONTRACT_STATUSES = ['outstanding', 'in_progress', 'finished'] as const

export type FreightDiscountField = 'code' | 'percent' | 'last_day' | 'routes'

/** The new-code form as the API takes it, or the first box that can't be sent. */
export function read_freight_discount_code(form: FormData): { payload: FreightDiscountCodeCreate } | { invalid: FreightDiscountField } {
    const code = form_text(form, 'code').toUpperCase()
    if (!/^[A-Z0-9]{4,20}$/.test(code))
        return { invalid: 'code' }
    const percent_text = form_text(form, 'percent').replace(/%$/, '').trim()
    const percent = /^\d+$/.test(percent_text) ? Number(percent_text) : 0
    if (percent < 1 || percent > 100)
        return { invalid: 'percent' }
    const last_day = form_text(form, 'last_day')
    if (!/^\d{4}-\d{2}-\d{2}$/.test(last_day))
        return { invalid: 'last_day' }
    const all_routes = form_text(form, 'scope') !== 'some'
    const route_ids = all_routes ? [] : form.getAll('route_ids').map(Number).filter((id) => id > 0)
    if (!all_routes && route_ids.length === 0)
        return { invalid: 'routes' }
    return { payload: { code, percent, last_day, all_routes, route_ids } }
}
