// What Market, Freight, Ship orders and idle assets say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { hauling_overview } from '../../rust/fixtures/features/freight-ships'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({ led_corporations: [] }), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import BuybackSettings from '@/pages/partials/buyback_settings_component.astro'
import BuybackHistory from '@/pages/market/buyback/history.astro'
import FreightSettings from '@/pages/partials/freight_settings_component.astro'
import FreightRoutes from '@/pages/partials/freight_routes_component.astro'
import ShipHaulers from '@/pages/partials/freight_ship_haulers_component.astro'
import Hubs from '@/pages/partials/market_hubs_component.astro'
import SeedingOrder from '@/pages/partials/seeding_order_component.astro'
import Exports from '@/pages/partials/exports_component.astro'
import ExportsOffer from '@/pages/partials/exports_offer_component.astro'
import AssetsPilots from '@/pages/partials/assets_pilots_component.astro'
import AssetsPrivacy from '@/pages/partials/assets_privacy_component.astro'
import AssetsOrganizers from '@/pages/partials/assets_organizers_component.astro'

type Fields = Record<string, string>

async function post(component: any, query: string, form: Fields = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/${query}`, { method: 'POST', body: new URLSearchParams(form), headers: { 'HX-Request': 'true' } }),
    })
}
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
const said = async (component: any, query: string, form: Fields = {}) => toast(await post(component, query, form))?.text

/** Answers GETs with `read`, and every change with `changed` or the refusal. */
const answers = (read: (path: string) => unknown, changed: unknown | Error = {}) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (!options.method || options.method === 'GET') return read(String(url))
        if (changed instanceof Error) throw changed
        return changed
    })
const refused = new Error('Only the owner can do this', { cause: 403 })

beforeEach(() => void request.mockReset())

describe('Buyback settings', () => {
    const settings = {
        active: true, demand_jita_buy: 0.9, surplus_jita_buy: 0.8, ore_refine: 0.9, categories: ['mineral'],
        items: [{ type_id: 34, name: 'Tritanium', category: 'mineral', category_label: 'Minerals', active: true, pays_rate: 0.9 }],
        stations: [{ location_id: 5, name: 'Amo', main: true }],
        coordinators: [{ user_id: 3, character_id: 90, name: 'Runa Sted' }],
    }
    beforeEach(() => answers(() => settings))

    test.each<[string, Fields, string]>([
        ['Rates saved', 'rates', { demand_jita_buy: '90', surplus_jita_buy: '80', ore_refine: '90' }],
        ['Tritanium added', 'items', { action: 'add_item', type_id: '34', category: '' }],
        ['Pyerite removed', 'item&type_id=35', { action: 'remove', name: 'Pyerite' }],
        ['Amo added', 'stations', { location_id: '5' }],
        ['Amo is the main station', 'stations', { action: 'main', location_id: '5', name: 'Amo' }],
        ['Runa Sted added', 'coordinators', { character_id: '90' }],
        ['Kael Oru removed', 'coordinators', { action: 'remove', user_id: '4', name: 'Kael Oru' }],
    ])('%s', async (text, part, form) => {
        expect(await said(BuybackSettings, `?part=${part}`, form)).toBe(text)
    })

    test('a removed item leaves the list, and a refused rate says why in the form', async () => {
        const removed = await (await post(BuybackSettings, '?part=item&type_id=35', { action: 'remove', name: 'Pyerite' })).text()
        expect(removed).not.toContain('Pyerite')
        const response = await post(BuybackSettings, '?part=rates', { demand_jita_buy: '190', surplus_jita_buy: '80', ore_refine: '90' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('role="alert"')
    })
})

describe('Buyback history', () => {
    test('a cancelled order goes back to its page with a toast, and a refusal says why', async () => {
        answers(() => null)
        const done = await post(BuybackHistory, '', { action: 'cancel', order_id: '7' })
        expect(done.status).toBe(302)
        expect(done.headers.get('Location')).toBe('/market/buyback/history/?order=7')

        answers(() => null, new Error('It is already complete', { cause: 409 }))
        const failed = await post(BuybackHistory, '', { action: 'cancel', order_id: '7' })
        expect(failed.status).toBe(200)
        const html = await failed.text()
        expect(html.replaceAll('&#39;', "'")).toContain("The order wasn't cancelled. It is already complete")
        expect(html).toContain('order=7')
    })
})

describe('Freight settings', () => {
    test('adding systems counts the new ones, and keeps the unknown ones in the form', async () => {
        const system = (name: string) => ({ id: 1, system_id: 1, name, system_name: name })
        answers(() => [], { added: [system('Amamake'), system('Vard')], already: [], unknown: ['Jitta'] })
        const response = await post(FreightSettings, '?part=systems', { action: 'add', names: 'Amamake, Vard, Jitta' })
        expect(toast(response)).toEqual({ text: '2 systems added' })
        expect(await response.text()).toContain('Jitta')
    })

    const place = (location_id: number, short_name: string) => ({ location_id, short_name, name: short_name })
    const route = {
        route_id: 4, origin: place(1, 'Jita'), destination: place(2, 'Amamake'), active: false, route_type: 'standard', isk_per_m3: 900, xl_fee_millions: 0,
        fixed_fee_millions: 0, expiration_days: 3, days_to_complete: 3, quote: null, problems: [],
    }
    const routes = (path: string) => path.includes('/routes') ? { routes: [route], locations: [] } : {}

    test('a route is named by its two ends', async () => {
        answers(routes)
        expect(await said(FreightRoutes, '?part=delete&id=4')).toBe('Jita to Amamake removed')
    })

    test('a switch that fails goes back, and says the route was not turned on', async () => {
        answers(routes, refused)
        const response = await post(FreightRoutes, '?part=switch&id=4', { active: 'on' })
        expect(response.status).toBe(400)
        expect(toast(response)).toEqual({ text: "The route wasn't turned on. Only the owner can do this", tone: 'failed' })
        answers(routes, new Error('down'))
        expect(toast(await post(FreightRoutes, '?part=switch&id=4'))).toMatchObject({ text: "The route wasn't turned off", action: { label: 'Try again' } })
    })

    test.each<[string, Fields]>([
        ['Runa Sted approved', { action: 'approve', user_id: '3', name: 'Runa Sted', limit: '2B' }],
        ['Runa Sted declined', { action: 'decline', user_id: '3', name: 'Runa Sted' }],
        ['Runa Sted can carry 2B ISK', { action: 'limit', user_id: '3', name: 'Runa Sted', limit: '2B' }],
        ['Runa Sted removed', { action: 'remove', user_id: '3', name: 'Runa Sted' }],
        ['Haul ended', { action: 'end', booking_id: '8' }],
    ])('haulers: %s', async (text, form) => {
        answers(() => hauling_overview, hauling_overview)
        expect(await said(ShipHaulers, '', form)).toBe(text)
    })

    test('a limit that is no amount is said in the form alone', async () => {
        answers(() => hauling_overview, hauling_overview)
        expect(await said(ShipHaulers, '', { action: 'approve', user_id: '3', name: 'Runa Sted', limit: 'lots' })).toBeUndefined()
    })
})

describe('Market hubs', () => {
    const hub = { location_id: 5, location_name: 'Amamake VI', short_name: 'AMA', solar_system_name: 'Amamake' }
    beforeEach(() => answers(() => ({ contracts: [], fittings: [], items: [], doctrines: [] }), hub))

    test('adding and removing say so on the page that opens next', async () => {
        const added = await post(Hubs, '?part=add', { location_id: '5' })
        expect(added.headers.get('HX-Redirect')).toContain('location_id=5')
        expect(toast(added)).toEqual({ text: 'Amamake added' })
        expect(await said(Hubs, '?part=remove&location_id=5&name=Amamake')).toBe('Amamake removed')
    })

    test('a stock change names the hub, and its forms keep the name', async () => {
        const response = await post(Hubs, '?part=stock&location_id=5&name=Amamake', { action: 'item_amount', type_id: '34', quantity: '12,000' })
        expect(toast(response)).toEqual({ text: 'Amamake saved' })
        expect(await response.text()).toContain('name=Amamake')
        expect(await said(Hubs, '?part=stock&location_id=5&name=Amamake', { action: 'item_amount', type_id: '34', quantity: 'lots' })).toBeUndefined()
    })
})

test('a seeding order links to the list of orders', async () => {
    answers(() => [])
    expect(toast(await post(SeedingOrder, '?action=save', { quantity_i519: '5' }))).toEqual({ text: 'Order saved', link: { label: 'View', href: '#seeding-orders' } })
})

describe('Idle assets', () => {
    test.each<[string, any, string, Fields, unknown, string]>([
        ['stopping an export offer', Exports, '?offer=3', {}, {}, 'Offer stopped'],
        ['offering to buy', ExportsOffer, '', { location: '1', percent: '90', budget: '1,000' }, { offer_id: 3 }, 'Offer posted'],
        ['asking pilots', AssetsPilots, '?key=1', { pilot: '1:2', note: '' }, { asked: 3, skipped: 0 }, '3 pilots asked'],
        ['keeping assets private', AssetsPrivacy, '', { private: '1' }, { private: true }, 'Your assets are private'],
        ['sharing them again', AssetsPrivacy, '', {}, { private: false }, 'Your assets are shared again'],
        ['adding an organizer', AssetsOrganizers, '', { pilot_name: 'Runa Sted' }, {}, 'Runa Sted added'],
        ['removing one', AssetsOrganizers, '?remove=4', { pilot_name: 'Runa Sted' }, {}, 'Runa Sted removed'],
    ])('%s', async (_what, component, query, form, changed, text) => {
        request.mockImplementation(async (_url: string, options: { method?: string } = {}) => {
            if (!options.method || options.method === 'GET') throw new Error('not read here')
            return changed
        })
        expect(await said(component, query, form)).toBe(text)
    })

    test('pilots who were not asked are said in the page, not as done', async () => {
        answers(() => ({ pilots: [], stagings: [], more: 0 }), { asked: 0, skipped: 2 })
        const response = await post(AssetsPilots, '?key=1', { pilot: '1:2', note: '' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('2 not asked')
    })
})
