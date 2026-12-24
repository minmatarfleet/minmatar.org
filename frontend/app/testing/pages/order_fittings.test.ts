// The Fittings tab of an industry order (#3891): who gets it, what is sent, and the tool inside it.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { builder, coming_back, owner } from '../../rust/fixtures/features/order-fittings'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } }))
const allowed = vi.hoisted(() => ({ value: true }))
const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => allowed.value }))
vi.mock('@helpers/onboarding/ordersRedirect', () => ({ should_redirect_to_orders_onboarding: async () => false }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import type { AstroGlobal } from 'astro'
import { has_order_fittings, open_order_fittings } from '@helpers/order_page'
import FittingsPartial from '@/pages/partials/order_fittings_component.astro'
import ToolPartial from '@/pages/partials/fitting_buy_order_component.astro'

async function call(component: any, query: string, form?: [string, string][]) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/${query}`, form
            ? { method: 'POST', body: new URLSearchParams(form), headers: { 'HX-Request': 'true' } }
            : {}),
    })
}
const text = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ')
const calls = () => request.mock.calls.map(([url, options]) => [options?.method ?? 'GET', String(url).replace(/^.*\/api/, '')])

beforeEach(() => {
    viewer.auth_token = 'token'
    allowed.value = true
    request.mockReset()
})

describe('who gets the tab', () => {
    const astro = {
        url: new URL('https://my.minmatar.org/industry/orders/57/fittings/'),
        params: { id: '57' },
        redirect: (location: string) => new Response(null, { status: 302, headers: { location } }),
    } as unknown as AstroGlobal

    test('the API decides, for pilots who may make fitting orders', async () => {
        request.mockResolvedValue({ available: true })
        expect(await has_order_fittings(astro, 57)).toBe(true)
        expect(calls()).toEqual([['GET', '/industry/orders/57/fittings/access']])
        request.mockClear()
        allowed.value = false
        expect(await has_order_fittings(astro, 57)).toBe(false)
        allowed.value = true
        viewer.auth_token = false
        expect(await has_order_fittings(astro, 57)).toBe(false)
        expect(request).not.toHaveBeenCalled()
    })

    test('no answer means no tab, not a broken order', async () => {
        vi.spyOn(console, 'log').mockImplementation(() => {})
        request.mockRejectedValue(new Error('down'))
        expect(await has_order_fittings(astro, 57)).toBe(false)
    })

    test('its address opens Items for a pilot without it, and the login signed out', async () => {
        request.mockResolvedValue({ available: false })
        expect((await open_order_fittings(astro)).response?.headers.get('location')).toBe('/industry/orders/57/')
        request.mockResolvedValue({ available: true })
        expect((await open_order_fittings(astro)).response).toBeNull()
    })
})

describe('the tab', () => {
    test('is refused without the right to make fitting orders', async () => {
        allowed.value = false
        expect((await call(FittingsPartial, '?order_id=57')).status).toBe(403)
        allowed.value = true
        expect((await call(FittingsPartial, '?order_id=0')).status).toBe(400)
        expect(request).not.toHaveBeenCalled()
    })

    test('a builder has a Deliver step and no fit to pick; the owner the other way round', async () => {
        request.mockResolvedValue(builder)
        const builders = await (await call(FittingsPartial, '?order_id=57')).text()
        expect(text(builders)).toContain('them to Huola, by freight contract or yourself')
        expect(text(builders)).toContain('Deliver')
        expect(builders).not.toContain('<select')

        request.mockResolvedValue(owner)
        const owners = await (await call(FittingsPartial, '?order_id=57')).text()
        expect(text(owners)).not.toContain('Deliver')
        expect(owners).toContain('name="fit_2"')
        expect(text(owners)).toContain('The site has no fit for this ship.')
    })

    test('a place the pilot may not see is not named', async () => {
        request.mockResolvedValue({ ...builder, location_name: '' })
        expect(text(await (await call(FittingsPartial, '?order_id=57')).text())).toContain('them to the delivery station')
    })

    test('making a list sends the ships with a number, then opens it', async () => {
        request.mockResolvedValue({ id: 71 })
        const response = await call(FittingsPartial, '?order_id=57', [
            ['item_id', '1'], ['quantity_1', '10'],
            ['item_id', '2'], ['quantity_2', '40'], ['fit_2', '31'],
            ['item_id', '3'], ['quantity_3', ''],
            ['item_id', '4'], ['quantity_4', '0'],
        ])
        expect(calls()).toEqual([['POST', '/industry/orders/57/fittings']])
        expect(request.mock.calls[0][1].body).toEqual({ lines: [
            { item_id: 1, quantity: 10, fitting_id: null },
            { item_id: 2, quantity: 40, fitting_id: 31 },
        ] })
        expect(response.headers.get('HX-Redirect')).toBe('/industry/orders/57/fittings/71/')
    })

    test('no ships picked asks for one, and makes nothing', async () => {
        request.mockResolvedValue(coming_back)
        const html = await (await call(FittingsPartial, '?order_id=57', [['item_id', '2'], ['quantity_2', '0']])).text()
        expect(calls()).toEqual([['GET', '/industry/orders/57/fittings']])
        expect(text(html)).toContain('Pick at least one ship.')
    })

    test('says so when nothing is left to fit', async () => {
        request.mockResolvedValue({ location_name: '', ships: [], purchase_lists: [] })
        expect(text(await (await call(FittingsPartial, '?order_id=57')).text())).toContain('You have no ships left to fit on this order.')
    })
})

describe('the tool inside the tab', () => {
    const list = {
        id: 71, status: 'draft', guide_step: 'stock', notes: '', owner_id: 1, owner_username: 'p', owner_character_id: 0,
        owner_character_name: '', stock_paste: '', include_hull: false, jita_checked_at: null, created_at: '', updated_at: '',
        is_owner: true, lines: [], items: [], multibuy: '', fits_eft: '', unresolved_stock_names: [], substitutions: [],
        active_jita_check: null, contract_prices: [], contract_markup_pct: '20', contract_markup_presets: [10, 20],
        contract_type: 'alliance', contract_fee_rates: null, multibuy_blocked: false, multibuy_block_reason: '',
        shopping_landed_complete: false, industry_order: { id: 57, location_id: 60015001, location_name: 'Huola' },
    }

    test('says nobody buys or moves anything, and links the freight calculator', async () => {
        request.mockResolvedValue(list)
        const html = await (await call(ToolPartial, '?order_id=71&industry_order_id=57')).text()
        expect(text(html)).toContain('Nobody buys or moves these for you. Buy them in Jita, then get them to Huola.')
        expect(html).toContain('/market/freight/calculator/?to=60015001')
        expect(html).not.toContain('id="fitting-buy-order-meta"')

        request.mockResolvedValue({ ...list, guide_step: 'contract' })
        expect(text(await (await call(ToolPartial, '?order_id=71&industry_order_id=57')).text())).toContain('Get them to Huola, then fit the ships yourself.')
    })

    test('its own page stays as it was', async () => {
        request.mockResolvedValue(list)
        const html = await (await call(ToolPartial, '?order_id=71')).text()
        expect(text(html)).not.toContain('Nobody buys or moves these for you.')
        expect(html).toContain('id="fitting-buy-order-meta"')
        expect(html).not.toContain('industry_order_id')
    })

    test("a list from another order doesn't open", async () => {
        request.mockResolvedValue(list)
        const html = await (await call(ToolPartial, '?order_id=71&industry_order_id=58')).text()
        expect(text(html)).toContain('This purchase list is not on this order.')
        expect(text(html)).not.toContain('Nobody buys')
    })

    test('deleting goes back to where the pilot was', async () => {
        request.mockResolvedValue(null)
        const remove: [string, string][] = [['action', 'delete_order']]
        expect((await call(ToolPartial, '?order_id=71&industry_order_id=57', remove)).headers.get('HX-Redirect')).toBe('/industry/orders/57/fittings/')
        expect((await call(ToolPartial, '?order_id=71', remove)).headers.get('HX-Redirect')).toBe('/market/fitting_orders/')
    })
})
