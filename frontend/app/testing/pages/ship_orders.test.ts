// Ship orders: what each press sends to the API, and what each viewer sees.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { catalog, contract_up, open_order, ordered, ready, to_buy } from '../../rust/fixtures/features/ship-orders'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } }))
const request = vi.hoisted(() => vi.fn())
const tester = vi.hoisted(() => ({ value: true }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => tester.value }))
vi.mock('@helpers/api.minmatar.org/client', () => ({ api_request: request }))

import OrderPartial from '@/pages/partials/ship_orders_order_component.astro'
import YoursPartial from '@/pages/partials/ship_orders_yours_component.astro'
import SupplyPartial from '@/pages/partials/ship_orders_supply_component.astro'

async function call(component: any, query = '', form?: [string, string][]) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/${query}`, form
            ? { method: 'POST', body: new URLSearchParams(form), headers: { 'HX-Request': 'true' } }
            : {}),
    })
}
const calls = () => request.mock.calls.map(([url, options]) => [options.method ?? 'GET', String(url).replace(/^.*\/api\/market\/ship-orders/, '')])
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show']?.text
const act = (action: string): [string, string][] => [['action', action], ['order_id', '7']]

beforeEach(() => {
    viewer.auth_token = 'token'
    tester.value = true
    request.mockReset()
})

test('only testers get the tabs', async () => {
    for (const component of [OrderPartial, YoursPartial, SupplyPartial]) {
        tester.value = false
        expect((await call(component)).status).toBe(403)
        tester.value = true
        viewer.auth_token = false
        expect((await call(component)).status).toBe(403)
        viewer.auth_token = 'token'
    }
    expect(request).not.toHaveBeenCalled()
})

describe('Order', () => {
    test('another place keeps the ships picked and the doctrine', async () => {
        request.mockResolvedValue(catalog)
        const html = await (await call(OrderPartial, '?destination_id=1002&doctrine=2&ship=11:5&ship=15:2')).text()
        expect(calls()[0][1]).toContain('destination_id=1002')
        // The Devoter has no price, so it can't stay picked.
        expect(html.replaceAll('&#34;', '"').replaceAll('&quot;', '"')).toContain('"picks":{"11":5}')
        expect(html).toContain('No price yet')
        expect(html).toMatch(/<option value="2" selected[^>]*>\s*Frigates/)
    })

    test('ordering sends the ships and the price shown, then goes to Your orders', async () => {
        request.mockResolvedValue(ordered)
        const response = await call(OrderPartial, '', [['destination_id', '1001'], ['ship', '11:5'], ['ship', '14:4'], ['price', '1805000000']])
        expect(calls()).toEqual([['POST', '']])
        expect(request.mock.calls[0][1].body).toEqual({
            destination_id: 1001, price: 1805000000,
            ships: [{ fitting_id: 11, quantity: 5 }, { fitting_id: 14, quantity: 4 }],
        })
        expect([...response.headers.values()].join()).toContain('/market/ship-orders/yours/')
    })

    test('a refused order keeps the ships and says why', async () => {
        request.mockImplementation(async (_url: string, options: { method?: string }) => {
            if (options.method === 'POST') throw new Error('The price is now 2 ISK.')
            return catalog
        })
        const html = await (await call(OrderPartial, '', [['destination_id', '1001'], ['ship', '11:5'], ['price', '1']])).text()
        expect(html).toContain('role="alert"')
        expect(html.replaceAll('&#34;', '"').replaceAll('&quot;', '"')).toContain('"picks":{"11":5}')
    })

    test('says so when no route leads anywhere', async () => {
        request.mockResolvedValue({ ...catalog, destination: null, destinations: [], fits: [] })
        expect(await (await call(OrderPartial)).text()).toContain('No freight route to order ships on')
    })
})

describe('Your orders', () => {
    test('cancels an order and opens a contract', async () => {
        request.mockResolvedValue({ orders: [] })
        const cancelled = await call(YoursPartial, '', act('cancel'))
        expect(toast(cancelled)).toBe('Order cancelled')
        expect(await cancelled.text()).toContain('Nothing on order')
        expect(calls()).toEqual([['DELETE', '/7']])

        request.mockReset()
        request.mockResolvedValue({ orders: [{ ...ready, id: 7 }] })
        const opened = await call(YoursPartial, '', act('open'))
        expect(calls()).toEqual([['POST', '/7/open'], ['GET', '/mine']])
        expect(toast(opened)).toBe('Opened in your EVE client')
    })
})

describe('Supply', () => {
    test('each press moves the order', async () => {
        const said = { take: 'Order taken', bought: 'Order marked as bought', sent: 'Order marked as sent', give_back: 'Order given back' }
        for (const [action, text] of Object.entries(said)) {
            request.mockReset()
            request.mockResolvedValue({ supplying: [to_buy], open: [open_order] })
            expect(toast(await call(SupplyPartial, '', act(action)))).toBe(text)
            expect(calls()).toEqual([['PATCH', '/7']])
            expect(request.mock.calls[0][1].body).toEqual({ action })
        }
    })

    test('a contract that is up waits for the buyer, and can no longer be given back', async () => {
        request.mockResolvedValue({ supplying: [contract_up], open: [] })
        const html = await (await call(SupplyPartial)).text()
        expect(html).toContain('Mara Oske has until')
        expect(html).not.toContain('Give this order back')
    })

    test('an unknown press changes nothing', async () => {
        request.mockResolvedValue({ supplying: [], open: [] })
        expect(await (await call(SupplyPartial, '', act('delete'))).text()).toContain('No open orders')
        expect(calls()).toEqual([['GET', '/supply']])
    })
})
