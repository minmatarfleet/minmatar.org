// Market contracts are for Alliance and Associate pilots: no Contracts tab, page or ship count for anyone else.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'

const viewer = { signed_in: true, allowed: false, items: 17 }

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => (viewer.signed_in ? { auth_token: 'token', user: { user_id: 1 } } : { auth_token: false, user: false }),
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({ features: [], legacy_permissions: [], gate_source: 'features', led_corporations: [], led_tribe_groups: [] }),
    can: (_gates: unknown, gate: string) => gate === 'market.contracts.view' && viewer.allowed,
}))
vi.mock('@helpers/api.minmatar.org/seeding', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/seeding')>()),
    get_seeding_markets: async () => [{ key: 'staging', name: 'Amamake', tracked: true }],
}))
vi.mock('@helpers/api.minmatar.org/market', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/market')>()),
    get_restock_count: async () => ({ location_id: 1, location_name: 'Amamake', items: viewer.items, ships: 6 }),
}))

import MarketPage from '../../src/pages/market.astro'
import ContractsPage from '../../src/pages/market/ops/contracts.astro'
import OrdersPage from '../../src/pages/market/ops.astro'

const render = async (page: any, path: string) => {
    const container = await AstroContainer.create()
    return container.renderToResponse(page, { request: new Request(`http://localhost${path}`) })
}
const CONTRACTS_LINK = 'href="/market/ops/contracts/"'

beforeEach(() => {
    viewer.signed_in = true
    viewer.allowed = false
    viewer.items = 17
})

test('a pilot outside the alliance has no Contracts tab and no contracts page', async () => {
    expect(await (await render(OrdersPage, '/market/ops/')).text()).not.toContain(CONTRACTS_LINK)
    expect((await render(ContractsPage, '/market/ops/contracts/')).status).toBe(403)
})

test('an alliance or associate pilot has both', async () => {
    viewer.allowed = true
    expect(await (await render(OrdersPage, '/market/ops/')).text()).toContain(CONTRACTS_LINK)
    expect((await render(ContractsPage, '/market/ops/contracts/')).status).toBe(200)
})

test('a signed-out visitor signs in first', async () => {
    viewer.signed_in = false
    const response = await render(ContractsPage, '/market/ops/contracts/')
    expect(response.status).toBe(302)
})

test('the Market card counts ships only for pilots who see contracts', async () => {
    expect(await (await render(MarketPage, '/market/')).text()).toContain('Restock 17 items.')
    viewer.allowed = true
    expect(await (await render(MarketPage, '/market/')).text()).toContain('Restock 17 items and 6 ships.')
})

test('the Market card never says fully stocked when only ships are missing', async () => {
    viewer.items = 0
    const html = await (await render(MarketPage, '/market/')).text()
    expect(html).toContain('See what to bring to Amamake.')
    expect(html).not.toContain('fully stocked')
})
