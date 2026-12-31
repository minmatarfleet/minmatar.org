import {
    get_loyalty_buy_options,
    get_loyalty_capabilities,
    get_loyalty_currencies,
    get_loyalty_sell_options,
    get_loyalty_stats,
    get_my_loyalty_orders,
    get_my_loyalty_purchases,
} from '@helpers/api.minmatar.org/loyalty'
import { get_characters_summary } from '@helpers/api.minmatar.org/characters'
import { tlf_currency } from '@helpers/loyalty_order_stats'
import { current_purchase, current_sale, was_turned_down, type BuyPage, type SellPage } from '@helpers/loyalty_trade'

/** Everything the Sell LP page shows, or null when we don't trade LP. */
export async function fetch_sell_page(auth_token: string | false, start_over = false): Promise<SellPage | null> {
    const currency = tlf_currency(await get_loyalty_currencies())
    if (!currency) return null
    const signed_out = { currency, signed_in: false, can_trade: false, characters: [], corporations: [], order: null, sales: [], median_seconds: null }
    if (!auth_token) return signed_out

    const [orders, capabilities, summary, stats, options] = await Promise.all([
        get_my_loyalty_orders(auth_token),
        get_loyalty_capabilities(auth_token),
        get_characters_summary(auth_token),
        // One line under the tracker: never worth an error.
        get_loyalty_stats(currency.id).catch((error) => {
            console.log(error)
            return null
        }),
        // Without them the pilot still sells from a character.
        get_loyalty_sell_options(auth_token).catch((error) => {
            console.log(error)
            return null
        }),
    ])
    return {
        currency,
        signed_in: true,
        can_trade: capabilities.can_trade,
        characters: [...summary.characters]
            .sort((a, b) => Number(b.is_primary) - Number(a.is_primary) || a.character_name.localeCompare(b.character_name))
            .map(({ character_id, character_name }) => ({ character_id, character_name })),
        corporations: options?.corporations ?? [],
        order: current_sale(orders, start_over),
        sales: orders,
        median_seconds: stats?.median_close_seconds ?? null,
    }
}

/** Everything the Buy LP page shows, or null when we don't trade LP. */
export async function fetch_buy_page(auth_token: string | false, start_over = false): Promise<BuyPage | null> {
    const currency = tlf_currency(await get_loyalty_currencies())
    if (!currency) return null
    if (!auth_token) return { currency, signed_in: false, options: null, purchase: null, purchases: [], turned_down: false }

    const purchases = await get_my_loyalty_purchases(auth_token)
    const purchase = current_purchase(purchases, start_over)
    return {
        currency,
        signed_in: true,
        options: !purchase && currency.allow_buy && currency.sell_isk_per_lp ? await get_loyalty_buy_options(auth_token, currency.id) : null,
        purchase,
        purchases,
        turned_down: was_turned_down(purchases),
    }
}
