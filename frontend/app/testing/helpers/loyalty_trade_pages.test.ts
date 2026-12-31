// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import {
    get_loyalty_purchases,
    get_my_loyalty_points,
    post_loyalty_purchase,
    post_loyalty_purchase_action,
    post_loyalty_sell_order,
} from '@helpers/api.minmatar.org/loyalty'
import { fetch_buy_page, fetch_sell_page } from '@helpers/fetching/loyalty_trade'
import { loyalty_buy_options, loyalty_purchase, loyalty_sale, loyalty_trade_currency } from '../../rust/fixtures/features/industry'

const API = '/api/industry/loyalty'
const route = (url: string) => url.slice(url.indexOf('/api/'))
const sent = () => client.api_request.mock.calls.map(([url, options]) => [route(url), options?.method, options?.token, options?.body])

let answers: Record<string, unknown>

beforeEach(() => {
    answers = {
        [`${API}/currencies`]: [loyalty_trade_currency],
        [`${API}/orders/mine`]: [],
        [`${API}/capabilities`]: { can_manage: false, can_trade: true },
        '/api/eveonline/characters/summary': {
            characters: [
                { character_id: 3, character_name: 'Zuri Kald', is_primary: false },
                { character_id: 2, character_name: 'Bren Kald', is_primary: false },
                { character_id: 1, character_name: 'Main Kald', is_primary: true },
            ],
        },
        [`${API}/stats`]: { median_close_seconds: 7200 },
        [`${API}/purchases/mine`]: [],
        [`${API}/buy-options`]: loyalty_buy_options,
        [`${API}/sell-options`]: { corporations: [{ id: 98700001, name: 'Boreal Foundry' }] },
    }
    client.api_request.mockReset()
    client.api_request.mockImplementation(async (url: string) => {
        const path = route(url).split('?')[0].replace(/\/$/, '')
        if (!(path in answers)) throw new Error(`No answer for ${path}`)
        if (answers[path] instanceof Error) throw answers[path]
        return answers[path]
    })
})

describe('fetch_sell_page', () => {
    it('lists the main character first and says who can sell', async () => {
        const page = await fetch_sell_page('token')
        expect(page?.characters.map((c) => c.character_name)).toEqual(['Main Kald', 'Bren Kald', 'Zuri Kald'])
        expect(page).toMatchObject({ signed_in: true, can_trade: true, order: null, median_seconds: 7200 })
    })

    it('offers the corporations to sell from, and still opens without them', async () => {
        expect((await fetch_sell_page('token'))?.corporations).toEqual([{ id: 98700001, name: 'Boreal Foundry' }])
        vi.spyOn(console, 'log').mockImplementationOnce(() => {})
        answers[`${API}/sell-options`] = new Error('down')
        expect(await fetch_sell_page('token')).toMatchObject({ can_trade: true, corporations: [] })
    })

    it('shows the sale in progress, and still opens without the stats', async () => {
        vi.spyOn(console, 'log').mockImplementationOnce(() => {})
        answers[`${API}/orders/mine`] = [loyalty_sale]
        answers[`${API}/stats`] = new Error('down')
        expect(await fetch_sell_page('token')).toMatchObject({ order: loyalty_sale, median_seconds: null })
    })

    it('asks for nothing personal when signed out, and is null when we trade no LP', async () => {
        expect(await fetch_sell_page(false)).toMatchObject({ signed_in: false, characters: [] })
        expect(client.api_request).toHaveBeenCalledTimes(1)
        answers[`${API}/currencies`] = []
        expect(await fetch_sell_page('token')).toBeNull()
    })
})

describe('fetch_buy_page', () => {
    it('gets the ships only when the pilot can order', async () => {
        expect((await fetch_buy_page('token'))?.options).toEqual(loyalty_buy_options)
        answers[`${API}/purchases/mine`] = [loyalty_purchase]
        expect(await fetch_buy_page('token')).toMatchObject({ purchase: loyalty_purchase, options: null })
    })

    it('sells nothing when buying is off or no selling price is set', async () => {
        for (const changes of [{ allow_buy: false }, { sell_isk_per_lp: null }]) {
            answers[`${API}/currencies`] = [{ ...loyalty_trade_currency, ...changes }]
            expect((await fetch_buy_page('token'))?.options).toBeNull()
        }
    })

    it('asks for nothing personal when signed out, and is null when we trade no LP', async () => {
        expect(await fetch_buy_page(false)).toMatchObject({ signed_in: false, options: null })
        expect(client.api_request).toHaveBeenCalledTimes(1)
        answers[`${API}/currencies`] = []
        expect(await fetch_buy_page('token')).toBeNull()
    })
})

describe('the loyalty trade API', () => {
    it('sends what each press needs', async () => {
        client.api_request.mockResolvedValue({})
        const sell = { loyalty_point_id: 1, quantity: 100_000, seller_character_id: 2, expected_isk_per_lp: 700 }
        const buy = { loyalty_point_id: 1, delivery: 'lp' as const, quantity: 5, items: [], send_to_id: 9, total_isk: 3_500 }
        await post_loyalty_sell_order('token', sell)
        await post_loyalty_purchase('token', buy)
        await post_loyalty_purchase_action('token', 7, 'refund')
        await get_loyalty_purchases('token')
        await get_my_loyalty_points('token', 1)
        expect(sent()).toEqual([
            [`${API}/orders`, 'POST', 'token', { ...sell, side: 'sell' }],
            [`${API}/purchases`, 'POST', 'token', buy],
            [`${API}/purchases/7/action`, 'POST', 'token', { action: 'refund' }],
            [`${API}/purchases`, undefined, 'token', undefined],
            [`${API}/my-lp?loyalty_point_id=1`, undefined, 'token', undefined],
        ])
    })
})
