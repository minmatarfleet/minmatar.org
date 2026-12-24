/** The Fittings tab of an industry order (#3891). */
import type { OrderFittingsLine } from '@dtypes/api.minmatar.org'
import { fitting_buy_status_label, is_fitting_buy_complete } from '@helpers/fitting_buy_status'

type Translate = (key: any) => string

/** The ships a pilot asked for: `item_id` repeated, with `quantity_<id>` and `fit_<id>`. A ship with no number is left out. */
export function read_order_fittings(form: FormData): OrderFittingsLine[] {
    return form.getAll('item_id').flatMap((value) => {
        const item_id = Number(value)
        const quantity = parseInt(String(form.get(`quantity_${item_id}`) ?? ''), 10)
        if (!(item_id > 0) || !(quantity > 0)) return []
        return [{ item_id, quantity, fitting_id: Number(form.get(`fit_${item_id}`)) || null }]
    })
}

const STEPS = {
    stock: 'fitting_buy.step_stock',
    purchase: 'fitting_buy.step_purchase',
    contract: 'fitting_buy.step_contract',
} as const

/** The step a purchase list is on, or that it is done. */
export function purchase_list_step(list: { status: string, guide_step: string }, t: Translate): string {
    if (is_fitting_buy_complete(list.status)) return fitting_buy_status_label(list.status, t)
    return t(STEPS[list.guide_step as keyof typeof STEPS] ?? STEPS.stock)
}
