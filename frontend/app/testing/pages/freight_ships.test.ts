// Freight › Ships and its settings: what each press sends to the API, and what each viewer sees.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { booked, hauling_overview, offer_options, picking, run_loading, run_on_second_route } from '../../rust/fixtures/features/freight-ships'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } }))
const request = vi.hoisted(() => vi.fn())
const manages = vi.hoisted(() => ({ value: true }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => manages.value }))
vi.mock('@helpers/api.minmatar.org/client', () => ({ api_request: request }))

import ShipsPartial from '@/pages/partials/freight_ships_component.astro'
import HaulersPartial from '@/pages/partials/freight_ship_haulers_component.astro'

const SITE = 'https://my.minmatar.org'

async function call(component: any, path: string, form?: [string, string][]) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`${SITE}${path}`, form ? { method: 'POST', body: new URLSearchParams(form) } : {}),
    })
}
const ships = (query = '', form?: Record<string, string>) => call(ShipsPartial, `/partials/freight_ships_component/${query}`, form && Object.entries(form))
const haulers = (form?: Record<string, string>) => call(HaulersPartial, '/partials/freight_ship_haulers_component/', form && Object.entries(form))
const calls = () => request.mock.calls.map(([url, options]) => [options.method ?? 'GET', String(url).replace(/^.*\/api\/freight/, ''), options.body])
const PICKER = 'id="ship-picker"'

/** Answers the state, and the offer options on their own endpoint. */
const answer = (state: object) => request.mockImplementation(async (url: string) => String(url).endsWith('/offer') ? offer_options : state)

beforeEach(() => {
    viewer.auth_token = 'token'
    manages.value = true
    request.mockReset()
})

describe('the Ships tab', () => {
    test('needs a login', async () => {
        viewer.auth_token = false
        expect((await ships()).status).toBe(403)
        expect(request).not.toHaveBeenCalled()
    })

    test('offers to haul only to pilots with a capital', async () => {
        answer(picking)
        const html = await (await ships()).text()
        expect(html).toContain(PICKER)
        expect(html).toContain('Offer to haul')
        request.mockReset()
        answer({ ...picking, has_capital: false })
        expect(await (await ships()).text()).not.toContain('Offer to haul')
        expect(calls()).toHaveLength(1)
    })

    test('opens on the route someone is heading along', async () => {
        answer({ ...run_on_second_route, has_capital: false })
        const html = await (await ships()).text()
        expect(html).toMatch(/<option value="1" selected[^>]*>\s*Amamake → Huola/)
        expect(html).toContain('route: 1,')
    })

    test('a pilot taken off the list keeps a booking and gets no picker', async () => {
        answer({ ...picking, can_book: false, bookings: [booked] })
        const html = await (await ships('?move=1')).text()
        expect(html).toContain('Send your contract')
        expect(html).not.toContain(PICKER)
        expect(html).not.toContain('Move more ships')
    })

    test('anyone else is told it is closed', async () => {
        answer({ ...picking, can_book: false })
        const html = await (await ships()).text()
        expect(html).toContain('Ships is only open to a few pilots')
        expect(html).not.toContain(PICKER)
    })

    test('with a booking, the picker waits behind a button', async () => {
        answer({ ...picking, bookings: [booked] })
        const html = await (await ships()).text()
        expect(html).toContain('Move more ships')
        expect(html).not.toContain(PICKER)
        expect(await (await ships('?move=1')).text()).toContain(PICKER)
    })

    test('without assets it asks for them', async () => {
        answer({ ...picking, assets_seen: false })
        const html = await (await ships()).text()
        expect(html).toContain('Share your assets')
        expect(html).not.toContain(PICKER)
    })

    test('books every ship picked', async () => {
        answer({ ...picking, has_capital: false, bookings: [booked] })
        const response = await call(ShipsPartial, '/partials/freight_ships_component/', [['action', 'book'], ['run_id', '1'], ['item_id', '1'], ['item_id', '2']])
        expect(calls()).toEqual([['POST', '/ships/bookings', { run_id: 1, item_ids: [1, 2] }]])
        expect(await response.text()).toContain('Send your contract')
    })

    test.each([
        [{ action: 'wait_room', origin_id: '1001', destination_id: '1002' }, ['POST', '/ships/waits', {}]],
        [{ action: 'wait_route', origin_id: '1001', destination_id: '1002' }, ['POST', '/ships/waits', { origin_id: 1001, destination_id: 1002 }]],
        [{ action: 'cancel_booking', booking_id: '11' }, ['DELETE', '/ships/bookings/11', undefined]],
        [{ action: 'help', booking_id: '11' }, ['POST', '/ships/bookings/11/help', undefined]],
        [{ action: 'ask_again', booking_id: '3' }, ['POST', '/ships/bookings/3/ask-again', undefined]],
        [{ action: 'offer', capital: '90000001:24483', route: '1001:1002', leaves_on: '2026-12-27' },
            ['POST', '/ships/run', { character_id: 90000001, type_id: 24483, origin_id: 1001, destination_id: 1002, leaves_on: '2026-12-27' }]],
        [{ action: 'day', leaves_on: '2026-12-28' }, ['PATCH', '/ships/run', { action: 'day', leaves_on: '2026-12-28' }]],
        [{ action: 'arrive' }, ['PATCH', '/ships/run', { action: 'arrive' }]],
    ])('sends %o', async (form, sent) => {
        answer({ ...picking, run: run_loading })
        await ships('', form)
        expect(calls()).toEqual([sent])
    })

    test('a refused booking says why and keeps the picker', async () => {
        request.mockImplementation(async (url: string) => {
            if (String(url).endsWith('/bookings'))
                throw new Error('This hauler has no room for these ships.')
            return { ...picking, has_capital: false }
        })
        const html = await (await ships('', { action: 'book', run_id: '1', item_id: '1' })).text()
        expect(html).toContain('This hauler has no room for these ships.')
        expect(html).toContain(PICKER)
    })

    test('an unknown action changes nothing', async () => {
        answer({ ...picking, has_capital: false })
        await ships('', { action: 'nonsense' })
        expect(calls()).toEqual([['GET', '/ships', undefined]])
    })
})

describe('Ship haulers in Freight settings', () => {
    test('is for freight managers', async () => {
        manages.value = false
        expect((await haulers()).status).toBe(403)
        expect(request).not.toHaveBeenCalled()
    })

    test.each([
        [{ action: 'settings', hauler_limit: '3B', program_limit: '12B', fee_per_m3: '60', deliver_days: '4' },
            ['PATCH', '/manage/ships', { hauler_limit: 3e9, program_limit: 12e9, fee_per_m3: 60, deliver_days: 4 }]],
        [{ action: 'approve', user_id: '5', limit: '1.5B' }, ['PATCH', '/manage/ships/haulers/5', { action: 'approve', limit: 1.5e9 }]],
        [{ action: 'decline', user_id: '5', limit: 'nonsense' }, ['PATCH', '/manage/ships/haulers/5', { action: 'decline' }]],
        [{ action: 'limit', user_id: '6', limit: '4B' }, ['PATCH', '/manage/ships/haulers/6', { action: 'limit', limit: 4e9 }]],
        [{ action: 'end', booking_id: '21' }, ['POST', '/manage/ships/bookings/21/end', undefined]],
        [{ action: 'remove', user_id: '6' }, ['PATCH', '/manage/ships/haulers/6', { action: 'remove' }]],
    ])('sends %o', async (form, sent) => {
        request.mockResolvedValue(hauling_overview)
        await haulers(form)
        expect(calls()).toEqual([sent])
    })

    test.each<Record<string, string>>([
        { action: 'approve', user_id: '5', limit: 'lots' },
        { action: 'settings', hauler_limit: '', program_limit: '12B', fee_per_m3: '60', deliver_days: '4' },
    ])('refuses an amount it can\'t read: %o', async (form) => {
        request.mockResolvedValue(hauling_overview)
        const html = await (await haulers(form)).text()
        expect(html).toContain('Write amounts like 2B or 500M.')
        expect(calls()).toEqual([['GET', '/manage/ships', undefined]])
    })
})

test.each([
    ['Booking cancelled', { action: 'cancel_booking', booking_id: '3' }],
    ['Date changed', { action: 'day', leaves_on: '2027-02-01' }],
    ['Run cancelled', { action: 'cancel' }],
])('Ships says: %s', async (text, form) => {
    answer(picking)
    const response = await ships('', form)
    expect(JSON.parse(response.headers.get('HX-Trigger') ?? '{}')).toEqual({ 'toast:show': { text } })
})

test('booking opens the contract steps, which say it', async () => {
    answer({ ...picking, bookings: [booked] })
    const response = await ships('', { action: 'book', run_id: '1', item_id: '2' })
    expect(response.headers.get('HX-Trigger')).toBeNull()
    expect(await response.text()).toContain('Send your contract')
})
