/**
 * The Sell LP and Buy LP pages: what each one shows (form or tracker) and the
 * steps of an order. Fetching is in helpers/fetching/loyalty_trade.ts.
 */
import type {
    LoyaltyBuyOptions,
    LoyaltyCurrency,
    LoyaltyMarketOrder,
    LoyaltyPurchase,
    LoyaltySell,
    LoyaltySellOptions,
} from '@dtypes/api.minmatar.org'
import { eve_day, eve_day_short } from '@helpers/date'
import type { i18n } from '@helpers/i18n'
import { get_corporation_logo, get_player_icon } from '@helpers/eve_image'
import { order_payout, send_lp_deadline } from '@helpers/loyalty_desk'
import { number_thousand_separator } from '@helpers/numbers'
import { query_string } from '@helpers/string'

type Translate = ReturnType<typeof i18n>['t']
type TranslatePath = (path: string) => string

export const SELL_PATH = '/industry/loyalty/'
export const BUY_PATH = '/industry/loyalty/buy/'
/** Where each page's partial swaps. */
export const SELL_ID = 'loyalty-sell'
export const BUY_ID = 'loyalty-buy'
/** How long a finished order stays on its page before the form comes back by itself. */
const SHOW_FINISHED_MS = 24 * 60 * 60 * 1000
export const FLEET_LOGO = '/images/fleet-logo-square.svg'

export interface TradeCharacter {
    character_id:   number
    character_name: string
}

/** What the pilot had picked: `seller` is a character id, or a `corporation_seller`. */
export interface SellPicked {
    seller:     string
    quantity:   number
}

const CORPORATION = 'corporation-'
/** A corporation in the form's one list of characters and corporations. */
export const corporation_seller = (id: number): string => `${CORPORATION}${id}`
export const corporation_seller_id = (seller: string): number | null =>
    seller.startsWith(CORPORATION) ? parseInt(seller.slice(CORPORATION.length)) || null : null

/** Who the order says the LP comes from. */
export function sell_from(seller: string): Pick<LoyaltySell, 'seller_character_id' | 'seller_corporation_id'> {
    const seller_corporation_id = corporation_seller_id(seller)
    return seller_corporation_id ? { seller_corporation_id } : { seller_character_id: parseInt(seller) || 0 }
}

export interface SellPage {
    currency:       LoyaltyCurrency
    signed_in:      boolean
    /** Selling is for our own pilots. */
    can_trade:      boolean
    characters:     TradeCharacter[]
    /** Corporations whose LP wallet they can sell from. */
    corporations:   LoyaltySellOptions['corporations']
    /** The order in progress, or the one that just finished. */
    order:          LoyaltyMarketOrder | null
    sales:          LoyaltyMarketOrder[]
    /** Half of last month's sales were paid within this many seconds. */
    median_seconds: number | null
}

export interface BuyPage {
    currency:       LoyaltyCurrency
    signed_in:      boolean
    options:        LoyaltyBuyOptions | null
    /** The order in progress, or the one that just finished. */
    purchase:       LoyaltyPurchase | null
    purchases:      LoyaltyPurchase[]
    /** We turned their last order down a moment ago. */
    turned_down:    boolean
}

const ACTIVE_SALE = ['open', 'claimed', 'awaiting_lp', 'awaiting_isk']
const OPEN_PURCHASE = ['answering', 'awaiting_isk', 'isk_received']

const recent = (at: Date | string | null | undefined, now: Date) =>
    Boolean(at) && now.getTime() - new Date(at!).getTime() < SHOW_FINISHED_MS

/** The sale to show instead of the form. `start_over` puts a finished one away. */
export function current_sale(orders: LoyaltyMarketOrder[], start_over: boolean, now: Date = new Date()): LoyaltyMarketOrder | null {
    const active = orders.find((order) => ACTIVE_SALE.includes(order.status))
    if (active || start_over) return active ?? null
    const newest = orders[0]
    return newest?.status === 'completed' && recent(newest.completed_at, now) ? newest : null
}

/** The purchase to show instead of the form. `start_over` puts a finished one away. */
export function current_purchase(purchases: LoyaltyPurchase[], start_over: boolean, now: Date = new Date()): LoyaltyPurchase | null {
    const open = purchases.find((purchase) => OPEN_PURCHASE.includes(purchase.status))
    if (open || start_over) return open ?? null
    const newest = purchases[0]
    return newest?.status === 'completed' && recent(newest.status_changed_at, now) ? newest : null
}

export function was_turned_down(purchases: LoyaltyPurchase[], now: Date = new Date()): boolean {
    return ['cant_fill', 'refunded'].includes(purchases[0]?.status) && recent(purchases[0].status_changed_at, now)
}

export const sell_url = (translatePath: TranslatePath, params: Record<string, string | number> = {}): string =>
    partial_url(translatePath, 'loyalty_sell_component', params)
export const buy_url = (translatePath: TranslatePath, params: Record<string, string | number> = {}): string =>
    partial_url(translatePath, 'loyalty_buy_component', params)

function partial_url(translatePath: TranslatePath, name: string, params: Record<string, string | number>): string {
    const query = query_string(params)
    return `${translatePath(`/partials/${name}/`)}${query ? `?${query}` : ''}`
}

/** Attributes of a control that turns the page's screen (`id`: SELL_ID or BUY_ID). */
export const turns_page = (id: string, url: string, method: 'get' | 'post' = 'get') => ({
    [`hx-${method}`]: url,
    'hx-target': `#${id}`,
    'hx-swap': 'innerHTML show:window:top',
    'hx-indicator': '.loader',
    'hx-disabled-elt': 'this',
})

export interface TradeStep {
    title:  string
    note:   string
    image:  string
    state:  'done' | 'now' | 'todo'
}

/** Where each amount of a sale goes, one per buyer. */
export interface SaleDestination {
    name:           string
    corporation_id: number | null
    amount:         number
}

/** Where the seller sends the LP. With one buyer the order's own destination wins: the team corrects it there. */
export function sale_destinations(order: LoyaltyMarketOrder): SaleDestination[] {
    const claims = (order.claims ?? []).filter((claim) => claim.destination_corporation_name)
    if (claims.length > 1 || (claims.length === 1 && !order.destination_character_name))
        return claims.map((claim) => ({
            name: claim.destination_corporation_name,
            corporation_id: claim.destination_corporation_id ?? null,
            amount: claim.amount,
        }))
    return order.destination_character_name
        ? [{ name: order.destination_character_name, corporation_id: order.destination_corporation_id ?? null, amount: claims[0]?.amount ?? order.quantity }]
        : []
}

const state_of = (index: number, now: number): TradeStep['state'] =>
    index < now ? 'done' : index === now ? 'now' : 'todo'

const portrait = (character_id: number | null | undefined) =>
    character_id ? get_player_icon(character_id, 128) : FLEET_LOGO

export interface Tracker {
    title:  string
    steps:  TradeStep[]
}

/** A sale's four steps and what the page says it is waiting for. */
export function sale_tracker(t: Translate, lang: string, order: LoyaltyMarketOrder): Tracker {
    // Which step is the pilot's or ours to do; 4 is all done.
    const now = order.status === 'completed' ? 4 : order.status === 'awaiting_isk' ? 3 : order.status === 'open' ? 1 : 2
    const lp = lp_text(t, order.quantity)
    const isk = isk_text(t, order_payout(order))
    const buyers = sale_destinations(order)
    const deadline = send_lp_deadline(order)
    const by = deadline ? eve_day_short(lang, deadline) : ''
    const face = portrait(order.seller_character_id ?? order.created_by_character_id)

    const title =
        now === 1 ? t('industry.loyalty.sell.finding') :
        now === 2 ? (by ? t('industry.loyalty.sell.send_by').replace('{date}', by) : t('industry.loyalty.sell.send')) :
        now === 3 ? t('industry.loyalty.sell.on_its_way') :
        t('industry.loyalty.sell.paid_title').replace('{isk}', isk)

    return {
        title,
        steps: [
            { title: t('industry.loyalty.step.placed'), note: lp, image: order.seller_corporation_id ? get_corporation_logo(order.seller_corporation_id, 128) : face, state: state_of(0, now) },
            now > 1
                ? {
                    title: t('industry.loyalty.step.buyer_found'),
                    note: buyers.map((buyer) => buyer.name).join(', '),
                    image: buyers[0]?.corporation_id ? get_corporation_logo(buyers[0].corporation_id, 128) : FLEET_LOGO,
                    state: 'done',
                }
                : { title: t('industry.loyalty.step.find_buyer'), note: t('industry.loyalty.step.we_do_this'), image: FLEET_LOGO, state: 'now' },
            {
                title: t(now > 2 ? 'industry.loyalty.step.lp_sent' : 'industry.loyalty.step.send_lp'),
                note: now === 2 && by ? t('industry.loyalty.step.by').replace('{date}', by) : lp,
                image: get_corporation_logo(order.corporation_id, 128),
                state: state_of(2, now),
            },
            { title: t(now > 3 ? 'industry.loyalty.step.paid' : 'industry.loyalty.step.get_paid'), note: isk, image: face, state: state_of(3, now) },
        ],
    }
}

/** What a purchase delivers: "810,000 LP" or "21 blueprints". */
export function purchase_goods(t: Translate, purchase: Pick<LoyaltyPurchase, 'delivery' | 'quantity' | 'items'>): string {
    if (purchase.delivery === 'lp') return lp_text(t, purchase.quantity)
    const count = purchase.items.reduce((sum, item) => sum + item.quantity, 0)
    return t(count === 1 ? 'industry.loyalty.blueprint' : 'industry.loyalty.blueprints').replace('{count}', String(count))
}

/** A purchase's steps. One that opened a ticket waits for our answer first. */
export function purchase_tracker(t: Translate, purchase: LoyaltyPurchase): Tracker {
    const wants_lp = purchase.delivery === 'lp'
    const isk = isk_text(t, purchase.total_isk)
    const paid = ['isk_received', 'completed'].includes(purchase.status)
    const sent = purchase.status === 'completed'
    const answering = purchase.status === 'answering'

    const title =
        answering ? t(purchase.ticket_url ? 'industry.loyalty.buy.ticket_open' : 'industry.loyalty.buy.ticket_opening') :
        sent ? t(wants_lp ? 'industry.loyalty.buy.has_lp' : 'industry.loyalty.buy.has_blueprints').replace('{name}', () => purchase.send_to_name) :
        paid ? t(wants_lp ? 'industry.loyalty.buy.lp_coming' : 'industry.loyalty.buy.blueprints_coming') :
        t('industry.loyalty.buy.send_isk')

    return {
        title,
        steps: [
            { title: t('industry.loyalty.step.placed'), note: purchase_goods(t, purchase), image: portrait(purchase.buyer_character_id), state: 'done' },
            ...(answering
                ? [{ title: t('industry.loyalty.step.we_answer'), note: t('industry.loyalty.step.in_ticket'), image: FLEET_LOGO, state: 'now' as const }]
                : []),
            {
                title: t(paid ? 'industry.loyalty.step.isk_received' : 'industry.loyalty.step.send_isk'),
                note: isk,
                image: answering ? portrait(purchase.buyer_character_id) : FLEET_LOGO,
                state: paid ? 'done' : answering ? 'todo' : 'now',
            },
            {
                title: t(
                    wants_lp
                        ? (sent ? 'industry.loyalty.step.lp_arrived' : 'industry.loyalty.step.we_send_lp')
                        : (sent ? 'industry.loyalty.step.blueprints_sent' : 'industry.loyalty.step.we_send_blueprints'),
                ),
                note: sent ? purchase.send_to_name : t('industry.loyalty.step.to').replace('{name}', () => purchase.send_to_name),
                image: get_corporation_logo(purchase.corporation_id, 128),
                state: sent ? 'done' : paid ? 'now' : 'todo',
            },
        ],
    }
}

export const lp_text = (t: Translate, lp: number): string =>
    t('industry.loyalty.lp_amount').replace('{lp}', number_thousand_separator(lp))
export const isk_text = (t: Translate, isk: number): string =>
    t('industry.loyalty.isk_amount').replace('{isk}', number_thousand_separator(isk))

export interface HistoryRow {
    date:       string
    buyer:      string
    buyer_logo: string | null
    isk_per_lp: number
    lp:         number
    isk:        number
}

const day_text = (t: Translate, lang: string, at: Date | string, now: Date) =>
    eve_day(at) === eve_day(now) ? t('industry.loyalty.today') : eve_day_short(lang, at)

/** "Your sales": the paid ones. */
export function sale_rows(t: Translate, lang: string, orders: LoyaltyMarketOrder[], now: Date = new Date()): HistoryRow[] {
    return orders.filter((order) => order.status === 'completed').map((order) => {
        const buyers = sale_destinations(order)
        return {
            date: day_text(t, lang, order.completed_at ?? order.updated_at, now),
            buyer: buyers.map((buyer) => buyer.name).join(', '),
            buyer_logo: buyers[0]?.corporation_id ? get_corporation_logo(buyers[0].corporation_id, 64) : null,
            isk_per_lp: order.isk_per_lp,
            lp: order.quantity,
            isk: order_payout(order),
        }
    })
}

/** "Your orders": the filled ones. */
export function purchase_rows(t: Translate, lang: string, purchases: LoyaltyPurchase[], now: Date = new Date()): HistoryRow[] {
    return purchases.filter((purchase) => purchase.status === 'completed').map((purchase) => ({
        date: day_text(t, lang, purchase.status_changed_at, now),
        buyer: '',
        buyer_logo: null,
        isk_per_lp: purchase.isk_per_lp,
        lp: purchase.quantity,
        isk: purchase.total_isk,
    }))
}

/** What the Buy form sent, as the API wants it. Ship counts come as `ship_<type id>`. */
export function parse_purchase(form: FormData) {
    const number = (name: string) => parseInt(String(form.get(name) ?? '').replace(/\D/g, '')) || 0
    const delivery = form.get('delivery') === 'blueprints' ? 'blueprints' as const : 'lp' as const
    const items = [...form.keys()]
        .map((key) => ({ type_id: parseInt(/^ship_(\d+)$/.exec(key)?.[1] ?? ''), quantity: number(key) }))
        .filter((item) => item.type_id > 0 && item.quantity > 0)
    return {
        loyalty_point_id: number('loyalty_point_id'),
        delivery,
        quantity: number('quantity'),
        items,
        send_to_id: number(delivery === 'lp' ? 'corporation' : 'character'),
        total_isk: number('total_isk'),
    }
}
