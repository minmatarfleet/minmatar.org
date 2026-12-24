/** What the Ship orders pages say about an order (docs/ship-orders.md). */
import type { MyShipOrder, SupplyOrder } from '@dtypes/api.minmatar.org'
import { eve_day_short } from '@helpers/date'
import { haul_day, type HaulStep } from '@helpers/ship_hauls'
import { t_key } from '@helpers/i18n'
import { counted, fill } from '@helpers/text'
import type { useTranslations } from '@i18n/utils'

type Translate = ReturnType<typeof useTranslations>
type Ships = MyShipOrder['ships']

/** What the pilot picked: fitting id → how many. */
export type ShipPicks = Record<string, number>

/** `ship=12:3` pairs, from the address or a posted form. */
export function read_ship_picks(values: FormDataEntryValue[]): ShipPicks {
    const picks: ShipPicks = {}
    for (const value of values) {
        const match = /^(\d+):(\d+)$/.exec(String(value))
        if (match && Number(match[2]) > 0)
            picks[match[1]] = Number(match[2])
    }
    return picks
}

/** "5 × Torpedo Typhoon, 3 × 10mn Guardian". */
export const ships_text = (ships: Ships): string => ships.map((ship) => `${ship.quantity} × ${ship.name}`).join(', ')

/** "10 ships ready in Rens" once the contract is up, "10 ships to Rens" before. */
export const order_title = (order: MyShipOrder, t: Translate): string =>
    counted(t, order.status === 'ready' ? 'ship_orders.ready_title' : 'ship_orders.title_to', order.ship_count, { place: order.destination.name })

const STEP_OF: Record<string, number> = { open: 0, buying: 1, bought: 1, sent: 2 }

/** Ordered, Buying parts, On the way, Ready: each with the day it happened or should. */
export function order_steps(order: MyShipOrder, t: Translate, lang: string, today: string): HaulStep[] {
    const now = STEP_OF[order.status] ?? 0
    const day = (iso: string) => iso === today ? t('ship_orders.today') : haul_day(iso, lang)
    return ([
        ['ordered', order.ordered_on],
        ['buying', order.buying_on],
        ['on_the_way', order.sent_on],
        ['ready', order.ready_on],
    ] as const).map(([key, on], index) => ({
        label: t(t_key('ship_orders.step.', key)),
        // A day that went by before its step was reached says nothing.
        note: index > now && on < today ? (index === 3 ? t('ship_orders.late') : '') : day(on),
        state: index < now ? 'done' : index === now ? 'now' : 'todo',
    }))
}

/** "Tue, Dec 29", the EVE day of a moment. */
export const moment_day = (iso: string, lang: string): string => eve_day_short(lang, iso, { weekday: true })

export type SupplyStepState = 'done' | 'now' | 'todo'

/** Buy the parts, send them, contract the ships. */
export function supply_steps(status: string): SupplyStepState[] {
    // With the contract up, the last step still waits for the buyer.
    const now = Math.min(['buying', 'bought', 'sent', 'ready'].indexOf(status), 2)
    return [0, 1, 2].map((index) => index < now ? 'done' : index === now ? 'now' : 'todo')
}

/** What the supplier has to change on the contract; "" when nothing is wrong. */
export const supply_problem = (order: SupplyOrder, t: Translate): string =>
    order.problem
        ? fill(t(t_key('ship_orders.problem.', order.problem)), {
            detail: order.problem_detail,
            price: order.price.toLocaleString('en-US'),
            place: order.location_name,
        })
        : ''
