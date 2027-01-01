// Sourcing: what each press sends to the API, and what each viewer sees.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { buying, manage, pilot, posted } from '../../rust/fixtures/features/sourcing'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } as { user_id: number } | false }))
const request = vi.hoisted(() => vi.fn())
const member = vi.hoisted(() => ({ value: true }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({ led_corporations: [] }), can: () => member.value }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import Partial from '@/pages/partials/sourcing_component.astro'
import OrdersPage from '@/pages/market/fitting_orders/index.astro'
import SourcingPage from '@/pages/market/fitting_orders/sourcing.astro'

async function call(component: any, form?: [string, string][], path = '/market/fitting_orders/') {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org${path}`, form
            ? { method: 'POST', body: new URLSearchParams(form), headers: { 'HX-Request': 'true' } }
            : {}),
    })
}
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show']?.text
const calls = () => request.mock.calls.map(([url, options]) => [options.method ?? 'GET', String(url).replace(/^.*\/api\/market\/sourcing/, ''), options.body])

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 1 }
    member.value = true
    request.mockReset()
    request.mockResolvedValue(pilot)
})

describe('the partial', () => {
    test('is for signed-in pilots', async () => {
        viewer.auth_token = false
        expect((await call(Partial)).status).toBe(403)
        expect(request).not.toHaveBeenCalled()
    })

    test('claiming sends the amount and the price shown', async () => {
        expect(toast(await call(Partial, [['action', 'claim'], ['item_id', '3'], ['quantity', '60'], ['price', '6694500']]))).toBe("You're bringing 60")
        expect(calls()).toEqual([['POST', '/items/3/claims', { quantity: 60, price: 6694500 }]])
    })

    test('posting sends the lines that are left', async () => {
        expect(toast(await call(Partial, [['action', 'post'], ['item_501', '30'], ['item_502', '15']]))).toBe("2 items posted")
        expect(calls()).toEqual([['POST', '/postings', { items: [{ type_id: 501, quantity: 30 }, { type_id: 502, quantity: 15 }] }]])
    })

    test('giving back ends that claim', async () => {
        expect(toast(await call(Partial, [['action', 'give_back'], ['claim_id', '9']]))).toBe("Item given back")
        expect(calls()).toEqual([['DELETE', '/claims/9', undefined]])
    })

    test('a refused claim says why and shows the tab again', async () => {
        request.mockImplementation(async (_url: string, options: { method?: string }) => {
            if (options.method) throw new Error('Only 5 are left.')
            return pilot
        })
        const refused = await call(Partial, [['action', 'claim'], ['item_id', '3'], ['quantity', '60'], ['price', '1']])
        expect(toast(refused)).toBeUndefined()
        const html = await refused.text()
        expect(html).toContain('Only 5 are left.')
        expect(html).toContain('Items needed')
    })

    test('a pilot sees no recommendations, and their items come before the ones needed', async () => {
        request.mockResolvedValue({ ...pilot, mine: [buying] })
        const html = await (await call(Partial)).text()
        expect(html).not.toContain('Post to pilots')
        expect(html.indexOf('sourcing-mine')).toBeLessThan(html.indexOf('sourcing-needed'))
        expect(html.indexOf('sourcing-mine')).toBeGreaterThan(0)
    })

    test('whoever posts sees Posted above Recommended', async () => {
        request.mockResolvedValue({ ...pilot, needed: [], manage: { ...manage, posted } })
        const html = await (await call(Partial)).text()
        expect(html.indexOf('sourcing-posted')).toBeGreaterThan(0)
        expect(html.indexOf('sourcing-posted')).toBeLessThan(html.indexOf('sourcing-recommended'))
        expect(html).not.toContain('sourcing-needed')
    })

    test('looks again while the recommendations are worked out', async () => {
        request.mockResolvedValue({ ...pilot, needed: [], manage: { ...manage, recommended: null } })
        const html = await (await call(Partial)).text()
        expect(html).toContain('load delay:15s')
        expect(html).not.toContain('Nothing to buy ahead')
    })

    test.each([[null, 'Nothing needed right now'], [{ ...manage, recommended: [] }, 'Nothing to buy ahead']])('an empty tab says so (%#)', async (managed, title) => {
        request.mockResolvedValue({ ...pilot, needed: [], manage: managed })
        expect(await (await call(Partial)).text()).toContain(title)
    })

    test('a failed fetch offers another try', async () => {
        request.mockRejectedValue(new Error('down', { cause: 500 }))
        expect(await (await call(Partial)).text()).not.toContain('id="sourcing"')
    })
})

describe('the pages', () => {
    test('Sourcing asks a visitor to log in', async () => {
        viewer.user = false
        expect((await call(SourcingPage)).status).toBe(302)
    })

    test('a pilot outside the alliance gets Sourcing without the Orders tab', async () => {
        const link = 'href="/market/fitting_orders/"'
        const tabs = async () => (await (await call(SourcingPage)).text()).match(/<nav[^>]*Fitting orders pages[\s\S]*?<\/nav>|<[^>]*aria-label="Fitting orders pages"[\s\S]*?<\/(?:ul|div)>/)?.[0] ?? ''
        expect(await tabs()).toContain(link)
        member.value = false
        expect(await tabs()).toContain('Sourcing')
        expect(await tabs()).not.toContain(link)
    })

    test('Orders sends whoever may not see them to Sourcing', async () => {
        member.value = false
        request.mockRejectedValue(new Error('Members only', { cause: 403 }))
        const response = await call(OrdersPage)
        expect([response.status, response.headers.get('location')]).toEqual([302, '/market/fitting_orders/sourcing/'])
        // Anything else is still an error on the page.
        request.mockRejectedValue(new Error('down', { cause: 500 }))
        expect(await (await call(OrdersPage)).text()).toContain('down')
    })
})
