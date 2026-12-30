import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

const { get_restock_count } = vi.hoisted(() => ({ get_restock_count: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/market', async (original) => ({ ...(await original<object>()), get_restock_count }))

// Ships are counted for pilots who see contracts (market_contracts_gate.test.ts has the others).
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<object>()),
    can: (_gates: unknown, gate: string) => gate === 'market.contracts.view',
}))

import MarketPage from '@/pages/market.astro'

const render = async () =>
    (await AstroContainer.create()).renderToString(MarketPage, { request: new Request('https://my.minmatar.org/market/') })

test('the Market seeding card says how much to restock', async () => {
    get_restock_count.mockResolvedValue({ location_id: 1, location_name: 'Amamake', items: 17, ships: 6 })
    expect(await render()).toContain('Restock 17 items and 6 ships.')
})

test('the page still loads when the count fails', async () => {
    get_restock_count.mockRejectedValue(new Error('timed out'))
    const html = await render()
    expect(html).toContain('See what to bring to Amamake.')
    expect(html.match(/class="[^"]*\blanding-card\b[^_"]*"/g)).toHaveLength(5)
})
