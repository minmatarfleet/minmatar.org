// @vitest-environment node
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from '@helpers/api.minmatar.org/seeding'
import { fetch_seeding_orders, run_order_action } from '@helpers/fetching/seeding'

const fetch_mock = vi.fn()

beforeEach(() => vi.stubGlobal('fetch', fetch_mock))
afterEach(() => {
    fetch_mock.mockReset()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

const answer = (body: unknown, status = 200) =>
    fetch_mock.mockImplementation(async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))

/** "PATCH /orders/3" of the last call, and what it sent. */
function last_call() {
    const [url, options = {}] = fetch_mock.mock.calls.at(-1)!
    return {
        call: `${options.method ?? 'GET'} ${String(url).split('/api/market/seeding')[1]}`,
        body: options.body ? JSON.parse(options.body) : undefined,
    }
}

describe('the seeding API', () => {
    it('asks for the lists and details of one market', async () => {
        answer([])
        await api.get_seeding_markets('token')
        expect(last_call().call).toBe('GET /markets')
        await api.get_seeding_items('token', 'staging')
        expect(last_call().call).toBe('GET /items?market=staging')
        await api.get_seeding_items('token', 'staging', 40520)
        expect(last_call().call).toBe('GET /items?market=staging&item=40520')
        await api.get_seeding_item('token', 'staging', 519)
        expect(last_call().call).toBe('GET /items/519?market=staging')
        await api.get_seeding_fits('token', 'deployment')
        expect(last_call().call).toBe('GET /fits?market=deployment')
        await api.get_seeding_fit('token', 'deployment', 12)
        expect(last_call().call).toBe('GET /fits/12?market=deployment')
        await api.get_seeding_report('token', 'staging')
        expect(last_call().call).toBe('GET /report?market=staging')
    })

    it('says who is asking, so a member gets the deployment, and works signed out', async () => {
        answer([])
        const sent = () => new Headers(fetch_mock.mock.calls.at(-1)![1]?.headers).get('Authorization')
        const reads = [
            (token: string | false) => api.get_seeding_markets(token),
            (token: string | false) => api.get_seeding_items(token, 'deployment'),
            (token: string | false) => api.get_seeding_item(token, 'deployment', 519),
            (token: string | false) => api.get_seeding_fits(token, 'deployment'),
            (token: string | false) => api.get_seeding_fit(token, 'deployment', 12),
            (token: string | false) => api.get_seeding_report(token, 'deployment'),
        ]
        for (const read of reads) {
            await read('token')
            expect(sent()).toBe('Bearer token')
            await read(false)
            expect(sent()).toBeNull()
        }
    })

    it('prices and saves an order with the same lines', async () => {
        answer({})
        const lines = [{ type_id: 519, quantity: 25 }]
        await api.quote_seeding_order('token', { market: 'staging', lines })
        expect(last_call()).toEqual({ call: 'POST /quote', body: { market: 'staging', lines } })
        await api.save_seeding_order('token', { market: 'staging', haul: 'self', lines })
        expect(last_call()).toEqual({ call: 'POST /orders', body: { market: 'staging', haul: 'self', lines } })
    })
})

describe('the orders on a list', () => {
    it('are not asked for when signed out', async () => {
        expect(await fetch_seeding_orders('', 'staging')).toBeNull()
        expect(fetch_mock).not.toHaveBeenCalled()
    })

    it('are null for a pilot who may not see them, and when they fail to load', async () => {
        vi.spyOn(console, 'log').mockImplementation(() => {})
        answer({ detail: 'No' }, 403)
        expect(await fetch_seeding_orders('token', 'staging')).toBeNull()
        answer({ detail: 'Down' }, 500)
        expect(await fetch_seeding_orders('token', 'staging')).toBeNull()
        answer([{ id: 1 }])
        expect(await fetch_seeding_orders('token', 'staging')).toEqual([{ id: 1 }])
    })
})

describe('the buttons on an order', () => {
    const post = (query: string, form?: Record<string, string>) =>
        new Request(`https://my.minmatar.org/partials/seeding_items_component?${query}`, {
            method: 'POST',
            body: new URLSearchParams(form ?? {}),
        })

    it('do nothing on a GET, signed out, without an order or for an unknown action', async () => {
        expect(await run_order_action('token', new Request('https://my.minmatar.org/?action=listed&order=3'))).toEqual({})
        expect(await run_order_action('', post('action=listed&order=3'))).toEqual({})
        expect(await run_order_action('token', post('action=listed'))).toEqual({})
        expect(await run_order_action('token', post('action=delete&order=3'))).toEqual({})
        expect(fetch_mock).not.toHaveBeenCalled()
    })

    it('mark the order as listed or cancelled', async () => {
        answer({})
        expect(await run_order_action('token', post('action=listed&order=3'))).toEqual({})
        expect(last_call()).toEqual({ call: 'PATCH /orders/3', body: { status: 'listed' } })
        await run_order_action('token', post('action=cancelled&order=3'))
        expect(last_call().body).toEqual({ status: 'cancelled' })
    })

    it('change how it gets there without redrawing the list', async () => {
        answer({})
        const { response } = await run_order_action('token', post('action=haul&order=3', { haul: 'self' }))
        expect(response?.status).toBe(204)
        expect(last_call().body).toEqual({ haul: 'self' })
    })

    it('say why when the order can\'t be changed', async () => {
        answer({ detail: 'This order is already closed.' }, 400)
        expect((await run_order_action('token', post('action=listed&order=3'))).error).toBeTruthy()
    })
})
