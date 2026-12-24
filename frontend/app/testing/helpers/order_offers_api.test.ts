import { afterEach, describe, expect, it, vi } from 'vitest'

import {
    delete_order_lp_offer,
    get_order_lp_needs,
    get_order_supply,
    post_order_lp_offer,
} from '@helpers/api.minmatar.org/industry'

const answer = (body: unknown, status = 200) => {
    const fetch_mock = vi.fn(async (..._args: any[]) => new Response(status === 204 ? null : JSON.stringify(body), { status }))
    vi.stubGlobal('fetch', fetch_mock)
    return fetch_mock
}

afterEach(() => vi.unstubAllGlobals())

describe("an order's needs and LP offers", () => {
    it('reads the materials and the LP without a login', async () => {
        const fetch_mock = answer({ minerals: [], pi: [], missing: ['Vindicator'] })
        expect((await get_order_supply(57)).missing).toEqual(['Vindicator'])
        expect(String(fetch_mock.mock.calls[0][0])).toMatch(/\/orders\/57\/supply$/)

        const lp_mock = answer([])
        expect(await get_order_lp_needs(57)).toEqual([])
        expect(String(lp_mock.mock.calls[0][0])).toMatch(/\/orders\/57\/lp-needs$/)
    })

    it('sends an offer, and takes it back', async () => {
        const body = { character_id: 1, corporation_id: 1000179, quantity: 1_200_000 }
        const post_mock = answer({}, 200)
        await post_order_lp_offer('token', 57, body)
        expect(String(post_mock.mock.calls[0][0])).toMatch(/\/orders\/57\/lp-offers$/)
        expect(JSON.parse(post_mock.mock.calls[0][1].body)).toEqual(body)

        const delete_mock = answer(null, 204)
        await delete_order_lp_offer('token', 57, 8)
        expect(String(delete_mock.mock.calls[0][0])).toMatch(/\/orders\/57\/lp-offers\/8$/)
        expect(delete_mock.mock.calls[0][1].method).toBe('DELETE')
    })

    it('tells the pilot why an offer was refused', async () => {
        answer({ detail: 'This order needs at most 4,000,000 LP.' }, 400)
        await expect(post_order_lp_offer('token', 57, { character_id: 1, corporation_id: 1, quantity: 9e9 }))
            .rejects.toThrow('at most 4,000,000 LP')
    })
})
