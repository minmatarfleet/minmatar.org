// What Industry and Loyalty Points say once something is done (docs/design/toasts). The planner's are in build_planner.test.ts.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { loyalty_currency, loyalty_purchase, loyalty_sale, loyalty_sale_with_buyer } from '../../rust/fixtures/features/industry'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({ led_corporations: [] }), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request, api_response: request }))

import OrderCancel from '@/pages/partials/order_cancel_component.astro'
import OrderItem from '@/pages/partials/order_item_component.astro'
import DeliveryButton from '@/pages/partials/order_delivery_button_component.astro'
import Coordinators from '@/pages/partials/order_coordinators_component.astro'
import IndustryManage from '@/pages/partials/industry_manage_component.astro'
import DeskPurchases from '@/pages/partials/loyalty_desk_purchases_component.astro'
import OrderTracker from '@/pages/partials/loyalty_order_tracker_component.astro'
import LoyaltyPrices from '@/pages/partials/loyalty_prices_component.astro'

type Fields = Record<string, string>

async function send(method: string, component: any, query: string, form: Fields = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/${query}`, { method, body: new URLSearchParams(form), headers: { 'HX-Request': 'true' } }),
    })
}
const post = (component: any, query: string, form: Fields = {}) => send('POST', component, query, form)
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null

/** Answers GETs with `read`, and every change with `changed` or the refusal. */
const answers = (read: (path: string) => unknown, changed: unknown | Error = {}) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (!options.method || options.method === 'GET') return read(String(url))
        if (changed instanceof Error) throw changed
        return changed
    })
const refused = new Error('Only the team can do this', { cause: 403 })
const broken = new Error('HTTP error! 500', { cause: 500 })

beforeEach(() => void request.mockReset())

describe('Industry orders', () => {
    const item = {
        id: 7, eve_type_id: 587, eve_type_name: 'Rifter', quantity: 50, unassigned_quantity: 45, self_assign_window_ends_at: '2030-01-01T00:00:00Z',
        assignments: [{ id: 9, quantity: 5, character_id: 90, character_name: 'Runa Sted', delivered_at: null, has_blueprints: true }],
    }
    const order = { id: 3, needed_by: '2030-01-01', created_at: '2026-12-01T00:00:00Z', fulfilled_at: null, character_id: 90, items: [item] }
    beforeEach(() => answers((url) => url.endsWith('/orderitems') ? [item] : order))

    test('a cancelled order goes back to the list and says so', async () => {
        const response = await post(OrderCancel, '?order_id=3', { reason: 'Not needed any more' })
        expect(toast(response)).toEqual({ text: 'Order cancelled' })
        expect(response.headers.get('HX-Redirect')).toBe('/industry/orders/')
    })

    test.each([
        ['Marked delivered', 'true'],
        ['Marked not delivered', 'false'],
    ])('%s', async (text, delivery) => {
        expect(toast(await send('PATCH', DeliveryButton, `?order_id=3&item_id=7&assignment_id=9&delivery=${delivery}`))).toEqual({ text })
    })

    test('a delivery that is refused says why', async () => {
        answers(() => order, refused)
        expect(toast(await send('PATCH', DeliveryButton, '?order_id=3&item_id=7&assignment_id=9&delivery=true')))
            .toEqual({ text: "The delivery wasn't marked. Only the team can do this", tone: 'failed' })
    })

    test('a claim that is not a number says so without Try again', async () => {
        const said = toast(await post(OrderItem, '?order_id=3&item_id=7', { quantity: '', character_id: '90' }))
        expect(said).toMatchObject({ text: expect.stringMatching(/^Your claim wasn't saved\. /), tone: 'failed' })
        expect(said.action).toBeUndefined()
    })

    test('coordinators that fail to save can be tried again', async () => {
        answers((url) => { if (url.endsWith('/orders/3')) throw broken; return [] }, broken)
        expect(toast(await send('DELETE', Coordinators, `?order_id=3&role=pi&coordinator_id=4`)))
            .toEqual({ text: "Coordinators weren't saved", tone: 'failed', action: { label: 'Try again', repeat: true } })
    })
})

describe('Industry settings', () => {
    const location = { location_id: 5, location_name: 'Amo VI', short_name: 'Amo', solar_system_name: 'Amo', active: true, order_count: 0 }
    test.each<[string, string, Fields]>([
        ['Amo saved', '?part=locations', { action: 'edit', location_id: '5', short_name: 'Amo' }],
        ['Saved', '?part=locations', { action: 'deactivate', location_id: '6' }],
    ])('%s', async (text, query, form) => {
        answers(() => [location])
        expect(toast(await post(IndustryManage, query, form))).toEqual({ text })
    })
})

describe('Loyalty Points', () => {
    const currency = { ...loyalty_currency, corporation_id: 1000182 }

    test.each([
        ['Order taken', 'take', {}],
        ['ISK marked received', 'isk_received', {}],
        ['LP sent to Boreal Foundry', 'sent', {}],
        ['Blueprints sent to Boreal Foundry', 'sent', { delivery: 'blueprints' }],
        ["Order closed", 'cant_fill', {}],
    ])('%s', async (text, action, changes) => {
        answers(() => [], { ...loyalty_purchase, ...changes })
        expect(toast(await post(DeskPurchases, `?purchase=4182&action=${action}`))).toEqual({ text })
    })

    test('a buyer step that is refused keeps the list and says why', async () => {
        answers(() => [loyalty_purchase], refused)
        const response = await post(DeskPurchases, '?purchase=4182&action=sent')
        expect(toast(response)).toEqual({ text: "The order wasn't updated. Only the team can do this", tone: 'failed' })
        expect(await response.text()).toContain('LP 4182')
    })

    test('a cancelled order says so, and LP sent is left to the tracker', async () => {
        answers((url) => url.includes('capabilities') ? { can_manage: false } : { ...loyalty_sale, status: 'cancelled' })
        expect(toast(await post(OrderTracker, `?order_id=${loyalty_sale.id}&action=cancel`))).toEqual({ text: 'Order cancelled' })
        answers((url) => url.includes('capabilities') ? { can_manage: false } : loyalty_sale_with_buyer)
        expect(toast(await post(OrderTracker, `?order_id=${loyalty_sale.id}&action=lp_sent`))).toBeNull()
    })

    test('saved prices say so on the page under the dialog', async () => {
        answers(() => [currency])
        const response = await post(LoyaltyPrices, '', { default_isk_per_lp: '700' })
        expect(toast(response)).toEqual({ text: 'Prices saved' })
        expect(response.headers.get('HX-Redirect')).toBeTruthy()
    })
})
