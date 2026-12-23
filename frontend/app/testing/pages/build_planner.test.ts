// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { build_ideas, build_loss, build_profit } from '../../rust/fixtures/features/industry'

const mocks = vi.hoisted(() => ({
    profit: vi.fn(),
    ideas: vi.fn(),
    search: vi.fn(),
    name: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/industry', async (original) => ({
    ...(await original<any>()),
    get_build_profit: mocks.profit,
    get_build_ideas: mocks.ideas,
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<any>()),
    search_buildable_types: mocks.search,
    get_item_name: mocks.name,
}))

import OldPlanner from '@/pages/industry/orders/planner.astro'
import PlannerPage from '@/pages/industry/planner/index.astro'
import ProfitPartial from '@/pages/partials/build_profit_component.astro'
import SearchPartial from '@/pages/partials/planner_product_search_component.astro'

async function render(component: any, path: string) {
    const container = await AstroContainer.create()
    return await container.renderToResponse(component, { request: new Request(`http://localhost${path}`) })
}
const html = async (component: any, path: string) => (await (await render(component, path)).text()).replace(/&#38;|&amp;/g, '&')

beforeEach(() => {
    mocks.profit.mockReset().mockResolvedValue(build_profit)
    mocks.ideas.mockReset().mockResolvedValue(build_ideas)
    mocks.search.mockReset().mockResolvedValue([{ type_id: 22456, type_name: 'Sabre' }])
    mocks.name.mockReset().mockResolvedValue('Sabre')
})

describe('without an item', () => {
    test('it asks what to build and shows ships that sell', async () => {
        const page = await html(PlannerPage, '/industry/planner/')
        expect(page).toContain('What do you want to build?')
        expect(page).toContain('Selling in Amamake')
        expect(page).toContain('/industry/planner/?type_id=24702"')
        expect(mocks.profit).not.toHaveBeenCalled()
    })

    test('a location the pilot came from stays in the links', async () => {
        const page = await html(PlannerPage, '/industry/planner/?location=huola')
        expect(page).toContain('type_id=24702&location=huola')
        expect(page).toContain('/partials/planner_product_search_component/?location=huola')
    })

    test('no ideas, or none to be had, leaves the search', async () => {
        mocks.ideas.mockResolvedValue([])
        expect(await html(PlannerPage, '/industry/planner/')).not.toContain('Selling in')
        mocks.ideas.mockRejectedValue(new Error('down'))
        expect(await html(PlannerPage, '/industry/planner/')).toContain('hx-target="#build-search-results"')
    })
})

describe('with an item', () => {
    test('it shows the best location and a plan with the same parts', async () => {
        const page = await html(PlannerPage, '/industry/planner/?type_id=22456')
        expect(mocks.profit).toHaveBeenCalledWith(22456, null, expect.anything())
        expect(page).toContain('267M')
        expect(page).toContain('3 weeks')
        expect(page).toMatch(/facility=amamake&build=16670%2C11532/)
        expect(page).toMatch(/id="build-at-amamake"[^>]*checked/)
    })

    test('a loss makes the plan a secondary button', async () => {
        const variant = (page: string) => page.match(/<a[^>]*orders\/planner\/\?type_id[^>]*>/)?.[0] ?? ''
        const profitable = variant(await html(PlannerPage, '/industry/planner/?type_id=22456'))
        mocks.profit.mockResolvedValue(build_loss)
        const loss = variant(await html(PlannerPage, '/industry/planner/?type_id=28668'))
        expect(profitable).toContain('primary')
        expect(loss).not.toContain('primary')
    })

    test('what no location can build says so', async () => {
        mocks.profit.mockResolvedValue(null)
        const page = await html(PlannerPage, '/industry/planner/?type_id=22456')
        expect(page).toContain('No location can build this.')
        expect(page).not.toContain('ISK required')
    })

    test('no such item is a 404', async () => {
        mocks.profit.mockResolvedValue(null)
        mocks.name.mockResolvedValue(undefined)
        expect((await render(PlannerPage, '/industry/planner/?type_id=99')).status).toBe(404)
        expect((await render(PlannerPage, '/industry/planner/?type_id=sabre')).status).toBe(404)
    })

    test('a failed look-up keeps the item and offers a retry', async () => {
        mocks.profit.mockRejectedValue(new Error('down'))
        const page = await html(PlannerPage, '/industry/planner/?type_id=22456&quantity=7')
        expect(page).toContain('Sabre')
        expect(page).toContain('/partials/build_profit_component/?type_id=22456')
        expect(page).not.toContain('ISK required')
    })
})

describe('changing the amount or the location', () => {
    test('answers with the table and the header, and moves the address', async () => {
        const response = await render(ProfitPartial, '/partials/build_profit_component/?type_id=22456&quantity=20&location=resbroko&open=resbroko')
        const partial = await response.text()
        expect(response.headers.get('HX-Replace-Url')).toBe('/industry/planner/?type_id=22456&quantity=20&location=resbroko')
        expect(partial).toMatch(/id="build-header"[^>]*hx-swap-oob="true"/)
        expect(partial).toMatch(/id="build-at-resbroko"[^>]*checked/)
        expect(partial).toContain('facility=resbroko')
        expect(partial).toMatch(/name="open"[^>]*value="resbroko"/)
    })

    test('an open location that is gone is not passed on', async () => {
        const partial = await html(ProfitPartial, '/partials/build_profit_component/?type_id=22456&open=%27%2Balert')
        expect(partial).not.toContain('alert')
    })

    test('a failure retries in place, without an item it is a 404', async () => {
        mocks.profit.mockRejectedValue(new Error('down'))
        expect(await html(ProfitPartial, '/partials/build_profit_component/?type_id=22456')).not.toContain('build-header')
        expect((await render(ProfitPartial, '/partials/build_profit_component/')).status).toBe(404)
    })
})

describe('searching', () => {
    test('each match links to its profit, at the location the pilot came from', async () => {
        const list = await html(SearchPartial, '/partials/planner_product_search_component/?q=sab&location=huola')
        expect(list).toContain('/industry/planner/?type_id=22456&location=huola')
    })

    test('one letter searches nothing, no match says so', async () => {
        expect(await html(SearchPartial, '/partials/planner_product_search_component/?q=s')).not.toContain('<ul')
        expect(mocks.search).not.toHaveBeenCalled()
        mocks.search.mockResolvedValue([])
        expect(await html(SearchPartial, '/partials/planner_product_search_component/?q=zz')).toContain('Nothing to build by that name.')
    })
})

test('the old planner without an item redirects here and keeps the location', async () => {
    const response = await render(OldPlanner, '/industry/orders/planner/?facility=huola')
    expect(response.status).toBe(302)
    expect(response.headers.get('Location')).toBe('/industry/planner/?location=huola')
})
