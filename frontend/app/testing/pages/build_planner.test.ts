// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import {
    build_help, build_ideas, build_invention, build_list, build_loss, build_own, build_profit, build_reaction, build_refining, build_sizes, plan_buy, plan_refine, plan_ship, plan_stock, saved_plans,
} from '../../rust/fixtures/features/industry'

const mocks = vi.hoisted(() => ({
    profit: vi.fn(),
    ideas: vi.fn(),
    search: vi.fn(),
    name: vi.fn(),
    list: vi.fn(),
    improvements: vi.fn(),
    help: vi.fn(),
    ask: vi.fn(),
    plans: vi.fn(),
    plan: vi.fn(),
    save: vi.fn(),
    change: vi.fn(),
    remove: vi.fn(),
    stock: vi.fn(),
    paste: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/industry', async (original) => ({
    ...(await original<any>()),
    get_build_profit: mocks.profit,
    get_build_ideas: mocks.ideas,
    read_build_list: mocks.list,
    get_build_improvements: mocks.improvements,
    set_refining_help: mocks.help,
    ask_refiner: mocks.ask,
    get_saved_plans: mocks.plans,
    get_saved_plan: mocks.plan,
    save_plan: mocks.save,
    change_saved_plan: mocks.change,
    delete_saved_plan: mocks.remove,
    get_pasted_stock: mocks.stock,
    paste_stock: mocks.paste,
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<any>()),
    search_buildable_types: mocks.search,
    get_item_name: mocks.name,
}))

import OldPlanner from '@/pages/industry/orders/planner.astro'
import PlannerPage from '@/pages/industry/planner/index.astro'
import PlanPage from '@/pages/industry/planner/plans/[plan_id].astro'
import AskPartial from '@/pages/partials/ask_refiner_component.astro'
import ImprovementsPartial from '@/pages/partials/build_improvements_component.astro'
import SavePlanPartial from '@/pages/partials/build_plan_component.astro'
import StepPartial from '@/pages/partials/build_plan_step_component.astro'
import ListPartial from '@/pages/partials/build_list_component.astro'
import ProfitPartial from '@/pages/partials/build_profit_component.astro'
import HelpPartial from '@/pages/partials/refining_help_component.astro'
import StockPartial from '@/pages/partials/build_stock_component.astro'
import SettingsPartial from '@/pages/partials/build_settings_component.astro'
import SearchPartial from '@/pages/partials/planner_product_search_component.astro'

async function render(component: any, path: string, init?: RequestInit) {
    const container = await AstroContainer.create()
    return await container.renderToResponse(component, { request: new Request(`http://localhost${path}`, init) })
}
const TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'pilot' }).encode()
const signed_in = { headers: { cookie: `auth_token=${TOKEN}`, 'HX-Request': 'true' } }
/** What the answer's toast says. */
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
const refused = (reason: string) => new Error(reason, { cause: 409 })
const post = (component: any, path: string, values: Record<string, string>, headers: Record<string, string> = { 'HX-Request': 'true' }) => {
    const body = new FormData()
    Object.entries(values).forEach(([name, value]) => body.set(name, value))
    return render(component, path, { method: 'POST', body, headers })
}
/** The tag with an id. */
const tag = (page: string, id: string) => page.match(new RegExp(`<[^>]*id="${id}"[^>]*>`))?.[0] ?? ''
/** What the API was asked for last. */
const asked = () => mocks.profit.mock.calls.at(-1)![0]
const html = async (component: any, path: string) => (await (await render(component, path)).text()).replace(/&#38;|&amp;/g, '&')

beforeEach(() => {
    mocks.profit.mockReset().mockResolvedValue(build_profit)
    mocks.ideas.mockReset().mockResolvedValue(build_ideas)
    mocks.search.mockReset().mockResolvedValue([{ type_id: 22456, type_name: 'Sabre' }])
    mocks.name.mockReset().mockResolvedValue('Sabre')
    mocks.plans.mockReset().mockResolvedValue([])
    mocks.plan.mockReset().mockResolvedValue(plan_buy)
    mocks.save.mockReset().mockResolvedValue(7)
    mocks.change.mockReset().mockResolvedValue(plan_ship)
    mocks.remove.mockReset().mockResolvedValue(undefined)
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
        expect(asked()).toMatchObject({ items: [{ type_id: 22456, quantity: null }], location: '', with_inventions: false })
        expect(page).toContain('267M')
        expect(page).toContain('3 weeks')
        expect(page).toMatch(/facility=amamake&build=16670%2C11532/)
        expect(page).toMatch(/id="build-at-amamake"[^>]*checked/)
        // The hint compares with the usual batch, which the address doesn't name.
        expect(page).toMatch(/build_improvements_component\/\?type_id=22456&quantity=20&location=amamake/)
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
        mocks.profit.mockResolvedValue({ ...build_profit, location: 'resbroko' })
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

describe('the tabs', () => {
    const page_on = (query: string) => html(PlannerPage, `/industry/planner/?type_id=22456${query}`)

    test('each is a link that keeps what was chosen', async () => {
        const page = await page_on('&quantity=20&buy=11532')
        expect(page).toContain('href="/industry/planner/?type_id=22456&quantity=20&tab=parts&buy=11532"')
        expect(page).toContain('tab=invention')
    })

    test('an item without parts to decide on or copies to invent has only its locations', async () => {
        mocks.profit.mockResolvedValue(build_loss)
        const page = await page_on('&tab=invention')
        expect(page).not.toContain('tab=parts')
        expect(page).toContain('id="build-at-amamake"')
    })

    test('a part the planner decides on sends nothing, one the pilot picked sends itself', async () => {
        const page = await page_on('&tab=parts&build=16670')
        expect(tag(page, 'part-11532-build')).not.toContain('value="build"')
        expect(tag(page, 'part-11532-buy')).toContain('value="buy"')
        expect(tag(page, 'part-16670-build')).toContain('value="build"')
        expect(page).toContain('+21M')
        expect(page).toContain('−2.3M')
    })

    test('a part that can only be bought is not listed', async () => {
        mocks.profit.mockResolvedValue({ ...build_profit, parts: [build_profit.parts[0], { ...build_profit.parts[3], can_build: false }] })
        expect(await page_on('&tab=parts')).not.toContain('Ion Thruster')
    })

    test('more than eight parts wait behind All', async () => {
        const parts = Array.from({ length: 9 }, (_, index) => ({ ...build_profit.parts[3], type_id: 100 + index }))
        mocks.profit.mockResolvedValue({ ...build_profit, parts })
        expect(await page_on('&tab=parts')).toContain('All 9')
    })

    test('the decryptors, with the planner\'s pick marked and not forced', async () => {
        mocks.profit.mockResolvedValue(build_invention)
        const page = await page_on('&tab=invention')
        expect(asked().with_inventions).toBe(true)
        expect(page).toContain('Accelerant')
        expect(page).not.toContain('Accelerant Decryptor')
        expect(page).toContain('No decryptor')
        expect(tag(page, 'blueprint-22456-34201')).toMatch(/value(=""| ).*checked/)
        expect(tag(page, 'blueprint-22456-none')).toContain('value="none"')
    })

    test('own copies ask for their ME and TE instead', async () => {
        mocks.profit.mockResolvedValue(build_invention)
        const page = await page_on('&tab=invention&blueprint=me3-6')
        expect(asked().items[0]).toMatchObject({ me: 3, te: 6 })
        expect(page).toMatch(/id="me-22456"[^>]*value="3"/)
        expect(page).not.toContain('Accelerant')
    })

    test('copies the pilot has in EVE count until they choose to invent', async () => {
        mocks.profit.mockResolvedValue(build_own)
        const page = await page_on('&tab=invention')
        expect(tag(page, 'source-22456-copies')).toContain('checked')
        expect(page).toMatch(/id="me-22456"[^>]*value="5"/)
        expect(page).toContain('name="own-22456" value="me5-14"')

        mocks.profit.mockResolvedValue({ ...build_invention, inventions: build_own.inventions })
        const invented = await page_on('&tab=invention&blueprint=invent')
        expect(asked().items[0]).toEqual({ type_id: 22456, quantity: null, use_own: false })
        expect(tag(invented, 'source-22456-invent')).toContain('checked')
        expect(tag(invented, 'blueprint-22456-34201')).toMatch(/value="invent".*checked/)
    })
})

describe('several items', () => {
    const LIST = '/industry/planner/?items=22456:20,24702:10,644:260'
    beforeEach(() => { mocks.profit.mockResolvedValue(build_list) })

    test('each has its amount, its profit and a way out of the list', async () => {
        const page = await html(PlannerPage, LIST)
        expect(page).toContain('Typhoon amount')
        expect(page).toContain('120M')
        expect(page).toMatch(/href="\/industry\/planner\/\?items=22456%3A20%2C24702%3A10"[^>]*aria-label="Remove Typhoon"/)
        expect(page).toContain('Sells in 7 weeks')
    })

    test('more than two months of sales: cutting it is the main action', async () => {
        const page = await html(PlannerPage, LIST)
        expect(page).toMatch(/<a[^>]*href="\/industry\/planner\/\?items=22456%3A20%2C24702%3A10%2C644%3A32"[^>]*primary|<a[^>]*primary[^>]*href="\/industry\/planner\/\?items=22456%3A20%2C24702%3A10%2C644%3A32"/)
        expect(page).toContain('Plan it anyway')
        expect(page).toMatch(/orders\/planner\/\?type_id=644/)
    })

    test('another is added from the search, up to ten', async () => {
        expect(await html(PlannerPage, LIST)).toMatch(/planner_product_search_component\/"[^>]*hx-include="#build-form"/)
        const full = Array.from({ length: 10 }, (_, index) => index + 1).join(',')
        expect(await html(PlannerPage, `/industry/planner/?items=${full}`)).not.toContain('planner_product_search_component')
        const found = await html(SearchPartial, '/partials/planner_product_search_component/?type_id=24702&quantity=10&add=1&q=sab')
        expect(found).toContain('/industry/planner/?items=24702%3A10%2C22456')
    })

    test('no location for all of them says so', async () => {
        mocks.profit.mockResolvedValue({ ...build_list, location: null, locations: [], parts: [] })
        expect(await html(PlannerPage, LIST)).toContain('No location can build all of these.')
        expect(await html(ProfitPartial, '/partials/build_profit_component/?items=1,2')).toContain('No location can build all of these.')
    })
})

describe('a pasted list', () => {
    const PASTE = { paste: '20 Sabre\n10 Hurricane' }
    const items = [{ type_id: 22456, name: 'Sabre', quantity: 20 }, { type_id: 24702, name: 'Hurricane', quantity: 10 }]

    test('all found: on to the list, with what was there', async () => {
        mocks.list.mockResolvedValue({ items, left_out: [] })
        const response = await post(ListPartial, '/partials/build_list_component/?type_id=644&quantity=3', PASTE)
        expect(mocks.list.mock.calls[0][0].split(/\r?\n/)).toEqual(['20 Sabre', '10 Hurricane'])
        expect(response.headers.get('HX-Redirect')).toBe('/industry/planner/?items=644%3A3%2C22456%3A20%2C24702%3A10')
    })

    test('an item that is there already takes the pasted amount', async () => {
        mocks.list.mockResolvedValue({ items, left_out: [] })
        const response = await post(ListPartial, '/partials/build_list_component/?items=22456:5:34201,644:3', PASTE)
        expect(response.headers.get('HX-Redirect')).toBe('/industry/planner/?items=22456%3A20%3A34201%2C644%3A3%2C24702%3A10')
    })

    test('something left out is named before going on', async () => {
        mocks.list.mockResolvedValue({ items, left_out: ['Tritanium'] })
        const response = await post(ListPartial, '/partials/build_list_component/', PASTE)
        const text = await response.text()
        expect(response.headers.get('HX-Redirect')).toBeNull()
        expect(text).toContain('Left out: Tritanium.')
        expect(text).toContain('items=22456%3A20%2C24702%3A10')
    })

    test('nothing to build, a failure and a plain GET', async () => {
        mocks.list.mockResolvedValue({ items: [], left_out: ['Tritanium'] })
        expect(await (await post(ListPartial, '/partials/build_list_component/', PASTE)).text()).toContain('Nothing in that list can be built.')
        mocks.list.mockRejectedValue(new Error('down'))
        expect(await (await post(ListPartial, '/partials/build_list_component/', PASTE)).text()).toContain('Search is unavailable')
        expect((await render(ListPartial, '/partials/build_list_component/')).status).toBe(404)
    })
})

describe('where it sells and who hauls it', () => {
    const PARTIAL = '/partials/build_profit_component/?type_id=22456'

    test('are picked on the page and kept for the next item', async () => {
        const response = await render(ProfitPartial, `${PARTIAL}&sell_in=jita_buy&hauler=me`)
        expect(asked().settings).toMatchObject({ sell_in: 'jita_buy', freight: false })
        const page = await response.text()
        expect(tag(page, 'build-hauler-me')).toContain('checked')
        expect(tag(page, 'build-hauler-alliance')).not.toContain('checked')
    })

    test('changing something else leaves them as they were', async () => {
        const cookie = `build_settings=${encodeURIComponent(JSON.stringify({ sell_in: 'jita', freight: false }))}`
        const container = await AstroContainer.create()
        await container.renderToResponse(ProfitPartial, { request: new Request(`http://localhost${PARTIAL}`, { headers: { cookie } }) })
        expect(asked().settings).toMatchObject({ sell_in: 'jita', freight: false })
    })

    test('every market shows its price and profit, and the usual one sends nothing', async () => {
        const page = await html(PlannerPage, '/industry/planner/?type_id=22456')
        for (const text of ['Jita sell', 'Jita buy', '48.1M\u00a0ISK each', '112M', '41M']) expect(page).toContain(text)
        expect(tag(page, 'build-sell-staging')).toMatch(/value(=""|(?!=))/)
        expect(tag(page, 'build-sell-staging')).toContain('checked')
        expect(tag(page, 'build-sell-jita')).toContain('value="jita"')
    })

    test('a pilot\'s Jita outlasts a reaction, where it is the usual market', async () => {
        mocks.profit.mockResolvedValue(build_reaction)
        const container = await AstroContainer.create()
        const at = async (cookie: string) => (await container.renderToResponse(ProfitPartial, { request: new Request(`http://localhost${PARTIAL}`, { headers: { cookie } }) })).text()
        const picked = `build_settings=${encodeURIComponent(JSON.stringify({ sell_in: 'jita' }))}`
        expect(tag(await at(picked), 'build-sell-jita')).toContain('value="jita"')
        expect(tag(await at(''), 'build-sell-jita')).not.toContain('value="jita"')
    })

    test('a market that doesn\'t trade it can\'t be picked', async () => {
        mocks.profit.mockResolvedValue(build_reaction)
        const page = await html(PlannerPage, '/industry/planner/?type_id=33362')
        expect(page).toContain('Not sold there')
        expect(tag(page, 'build-sell-staging')).toContain('disabled')
        expect(page).not.toContain('Sells in')
    })
})

describe('the settings', () => {
    const FORM = { query: 'type_id=644&quantity=3', buy_ore: 'on', max_job_hours: '', jita_percent: '0', refining_tax_percent: '' }

    test('are kept and reload the same choice', async () => {
        const response = await post(SettingsPartial, '/partials/build_settings_component/', FORM)
        expect(response.headers.get('HX-Redirect')).toBe('/industry/planner/?type_id=644&quantity=3')
        expect((await render(SettingsPartial, '/partials/build_settings_component/')).status).toBe(404)
    })

    test('only a changed ME or TE sets the blueprint', async () => {
        const to = async (values: Record<string, string>) =>
            (await post(SettingsPartial, '/partials/build_settings_component/', { ...FORM, ...values })).headers.get('HX-Redirect')
        expect(await to({ was: '10-20', me: '10', te: '20' })).not.toContain('blueprint')
        expect(await to({ was: '10-20', me: '8', te: '20' })).toContain('blueprint=me8-20')
    })

    test('ME and TE are asked for one blueprint only', async () => {
        const page = () => html(PlannerPage, '/industry/planner/?type_id=28668')
        mocks.profit.mockResolvedValue(build_loss)
        expect(await page()).toContain('name="was"')
        for (const other of [build_profit, build_list]) {
            mocks.profit.mockResolvedValue(other)
            expect(await page()).not.toContain('name="was"')
        }
    })
})

describe('your own stock', () => {
    const PATH = '/partials/build_stock_component/?type_id=644&quantity=3'
    const TRIT = { type_id: 34, name: 'Tritanium', quantity: 1000 }
    const paste = (text: string, headers = signed_in.headers) => post(StockPartial, PATH, { paste: text }, headers)

    test('is what a signed-in pilot\'s cost says, with a switch and a list to paste', async () => {
        mocks.profit.mockResolvedValue(build_own)
        const page = await (await render(PlannerPage, '/industry/planner/?type_id=22456', signed_in)).text()
        expect(page).toContain('Your blueprints, skills and stock')
        expect(page).toContain('Use your stock')
        expect(page).toContain('Paste stock')
        expect(page).toContain('\u2212240M')
        const signed_out = await html(PlannerPage, '/industry/planner/?type_id=22456')
        expect(signed_out).toContain('Researched blueprints and top refining skills')
        expect(signed_out).not.toContain('Use your stock')
        // Saving the settings leaves the switch on for when they sign in.
        expect(signed_out).toContain('type="hidden" name="use_stock" value="on"')
    })

    test('the list opens as it was pasted', async () => {
        mocks.stock.mockResolvedValueOnce({ lines: [TRIT], left_out: [] })
        const page = await (await render(StockPartial, PATH, signed_in)).text()
        expect(page).toContain('>Tritanium 1000</textarea>')
        mocks.stock.mockRejectedValueOnce(new Error('down'))
        const failed = await render(StockPartial, PATH, signed_in)
        expect(failed.headers.get('HX-Reswap')).toBe('none')
        expect(toast(failed)).toMatchObject({ tone: 'failed', action: { repeat: true } })
    })

    test('saved, the planner reloads and counts it; an empty one too', async () => {
        mocks.paste.mockResolvedValueOnce({ lines: [TRIT], left_out: [] })
        const response = await paste('Tritanium\t1000\r\n')
        expect(mocks.paste).toHaveBeenLastCalledWith(TOKEN, 'Tritanium\t1000\n')
        expect(response.headers.get('HX-Redirect')).toBe('/industry/planner/?type_id=644&quantity=3')
        expect(toast(response)).toEqual({ text: 'Stock saved' })
        mocks.paste.mockResolvedValueOnce({ lines: [], left_out: [] })
        expect((await paste('')).headers.get('HX-Redirect')).toContain('type_id=644')
    })

    test('what was left out is named; nothing read, or a failure, keeps the list', async () => {
        mocks.paste.mockResolvedValueOnce({ lines: [TRIT], left_out: ['Tritaniun'] })
        const answer = await paste('x')
        // The open dialog says it: a toast would stand over its button on a phone.
        expect(toast(answer)).toBeNull()
        const some = (await answer.text()).replace(/&#38;|&amp;/g, '&')
        expect(some).toContain('Stock saved')
        expect(some).toContain('Left out: Tritaniun.')
        expect(some).toContain('/industry/planner/?type_id=644&quantity=3')
        mocks.paste.mockResolvedValueOnce({ lines: [], left_out: ['Tritaniun'] })
        const none = await (await paste('Tritaniun 5')).text()
        expect(none).toContain('None of these are items in EVE.')
        expect(none).toContain('>Tritaniun 5</textarea>')
        mocks.paste.mockRejectedValueOnce(refused('Too long'))
        const failed = await paste('x')
        expect(failed.headers.get('HX-Reswap')).toBe('none')
        expect(toast(failed)).toEqual({ text: "Your stock wasn't saved. Too long", tone: 'failed' })
    })

    test('needs a pilot and a build', async () => {
        expect((await paste('x', { 'HX-Request': 'true' } as any)).status).toBe(403)
        expect((await render(StockPartial, '/partials/build_stock_component/', signed_in)).status).toBe(404)
    })
})

describe('who refines', () => {
    const PATH = '/industry/planner/?type_id=24694&quantity=10&tab=refining'
    beforeEach(() => mocks.profit.mockResolvedValue(build_refining))

    test('the pilot is asked for with their token, and the others only on the tab', async () => {
        await render(PlannerPage, PATH, signed_in)
        expect(asked()).toMatchObject({ refiner: null, with_refiners: true })
        expect(mocks.profit.mock.calls.at(-1)![2]).toBe(TOKEN)
        await render(PlannerPage, '/industry/planner/?type_id=24694&refiner=7', signed_in)
        expect(asked()).toMatchObject({ refiner: 7, with_refiners: false })
    })

    test('characters to pick and members to ask, with the message filled in', async () => {
        const page = (await (await render(PlannerPage, PATH, signed_in)).text()).replace(/&#38;|&amp;/g, '&')
        const { characters, helpers } = build_refining.refiners!
        expect(tag(page, `refiner-${characters[0].character_id}`)).toContain('checked')
        expect(tag(page, `refiner-${characters[1].character_id}`)).toContain(`value="${characters[1].character_id}"`)
        expect(page).toContain(`Ask ${helpers[0].character_name}`)
        expect(page).toContain('Could you refine ore for 10 Maelstrom for me in Amamake? All compressed: 8.7M Veldspar, 3.7M Plagioclase, 325K Zeolites.')
    })

    test('a helper picked shows, and the plan is saved with them', async () => {
        const helper = build_refining.refiners!.helpers[0]
        mocks.profit.mockResolvedValue({
            ...build_refining,
            locations: [{ ...build_refining.locations[0], refine_rate: 0.86 }],
            refiner: { character_id: helper.character_id, character_name: helper.character_name, is_own: false, implant_bonus: 0.04 },
        })
        const page = (await (await render(PlannerPage, `${PATH}&refiner=${helper.character_id}`, signed_in)).text()).replace(/&#38;|&amp;/g, '&')
        expect(page).toContain('Refines for you')
        expect(page).toContain(`refiner=${helper.character_id}&quot;}`)
    })

    test('signed out it says the best skills are assumed, and shows nobody', async () => {
        mocks.profit.mockResolvedValue({ ...build_refining, refiner: null, refiners: { characters: [], helpers: [], can_ask: false } })
        const page = await html(PlannerPage, PATH)
        expect(page).toContain('This profit assumes the best refining skills.')
        expect(page).toContain('Sign in to use yours')
        expect(page).not.toContain('People who can help')
        expect(await (await render(PlannerPage, PATH, signed_in)).text()).toContain('Add a character')
    })

    test('nothing to refine has no tab', async () => {
        mocks.profit.mockResolvedValue(build_profit)
        expect(await html(PlannerPage, '/industry/planner/?type_id=22456')).not.toContain('tab=refining')
    })
})

describe('the hint beside the profit', () => {
    const PATH = '/partials/build_improvements_component/?type_id=22456&quantity=20&location=huola'

    test('compares the sizes and keeps the rest of the choice', async () => {
        mocks.improvements.mockResolvedValue(build_sizes)
        const response = await render(ImprovementsPartial, PATH, signed_in)
        const hint = await response.text()
        expect(hint).toContain('25 wastes less')
        expect(hint).toContain('+1M\u00a0ISK each')
        expect(tag(hint, 'build-size-25')).toContain('checked')
        expect(hint).toMatch(/type="hidden" name="location" value="huola"/)
        expect(hint).not.toMatch(/type="hidden" name="quantity"/)
        expect(mocks.improvements.mock.calls.at(-1)![2]).toBe(TOKEN)
    })

    test('or leads to who can help', async () => {
        mocks.improvements.mockResolvedValue(build_help)
        const hint = await html(ImprovementsPartial, PATH)
        expect(hint).toContain('Get help refining')
        expect(hint).toContain('location=huola&tab=refining')
        expect(await html(ImprovementsPartial, `${PATH}&tab=refining`)).not.toContain('build-hint')
    })

    test('is left out without either, and when it fails', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {})
        mocks.improvements.mockResolvedValue({ sizes: [], suggested: null, help_isk: null })
        expect(await html(ImprovementsPartial, PATH)).not.toContain('build-hint')
        mocks.improvements.mockRejectedValue(new Error('down'))
        const response = await render(ImprovementsPartial, PATH)
        expect(response.status).toBe(200)
        expect(await response.text()).not.toContain('build-hint')
        expect((await render(ImprovementsPartial, '/partials/build_improvements_component/')).status).toBe(404)
    })
})

describe('refining for others', () => {
    const PATH = '/partials/refining_help_component/'

    test('switches on, off, and back when it fails', async () => {
        const send = async (values: Record<string, string>) => await (await post(HelpPartial, PATH, { character_id: '7', ...values }, signed_in.headers)).text()
        expect(tag(await send({ helps_others: 'on' }), 'helps-others-7')).toContain('checked')
        expect(mocks.help).toHaveBeenLastCalledWith(TOKEN, 7, true)
        expect(tag(await send({}), 'helps-others-7')).not.toContain('checked')
        expect(mocks.help).toHaveBeenLastCalledWith(TOKEN, 7, false)
        mocks.help.mockRejectedValueOnce(refused('Link Discord first'))
        const failed = await post(HelpPartial, PATH, { character_id: '7', helps_others: 'on' }, signed_in.headers)
        expect(tag(await failed.text(), 'helps-others-7')).not.toContain('checked')
        expect(toast(failed)).toEqual({ text: "That wasn't saved. Link Discord first", tone: 'failed' })
    })

    test('is for pilots who are signed in', async () => {
        expect((await post(HelpPartial, PATH, { character_id: '7' })).status).toBe(403)
        expect((await post(HelpPartial, PATH, {}, signed_in.headers)).status).toBe(404)
        expect((await render(HelpPartial, PATH, signed_in)).status).toBe(404)
    })
})

describe('asking someone to refine', () => {
    const PATH = '/partials/ask_refiner_component/'
    const FORM = { character_id: '7', name: 'Mirsa', yield: '86%', query: 'type_id=24694&quantity=10&refiner=7', message: 'Could\r\nyou?' }

    test('sends the message and offers the plan with their yield', async () => {
        const response = await post(AskPartial, PATH, FORM, signed_in.headers)
        const answer = (await response.text()).replace(/&#38;|&amp;/g, '&')
        expect(mocks.ask).toHaveBeenLastCalledWith(TOKEN, 7, 'Could\nyou?')
        expect(toast(response)).toEqual({ text: 'Sent to Mirsa' })
        expect(answer).toContain('answer you on Discord')
        expect(answer).toContain('Plan with 86% yield')
        expect(answer).toContain('/industry/planner/?type_id=24694&quantity=10&refiner=7')
    })

    test('a failure says why and keeps the message', async () => {
        mocks.ask.mockRejectedValueOnce(refused('They no longer help'))
        const response = await post(AskPartial, PATH, FORM, signed_in.headers)
        expect(response.headers.get('HX-Reswap')).toBe('none')
        expect(toast(response)).toMatchObject({ text: expect.stringMatching(/They no longer help$/), tone: 'failed' })
    })

    test('needs a pilot, someone to ask and a build', async () => {
        expect((await post(AskPartial, PATH, FORM)).status).toBe(403)
        expect((await post(AskPartial, PATH, { ...FORM, character_id: '' }, signed_in.headers)).status).toBe(404)
        expect((await post(AskPartial, PATH, { ...FORM, query: '' }, signed_in.headers)).status).toBe(404)
        expect((await render(AskPartial, PATH, signed_in)).status).toBe(404)
    })
})

describe('saved plans', () => {
    const PAGE = '/industry/planner/plans/7/'
    const STEP = '/partials/build_plan_step_component/?plan=7'
    const signed = signed_in.headers
    const text = async (response: Response) => (await response.text()).replace(/&#38;|&amp;/g, '&')
    const plan_page = async (path = PAGE, init: RequestInit = signed_in) => {
        const container = await AstroContainer.create()
        return await container.renderToResponse(PlanPage as any, { request: new Request(`http://localhost${path}`, init), params: { plan_id: '7' } })
    }

    test('the first screen shows them instead of the ships that sell', async () => {
        mocks.plans.mockResolvedValue(saved_plans)
        const page = await text(await render(PlannerPage, '/industry/planner/', signed_in))
        expect(page).toContain('Your plans')
        expect(page).toContain('/industry/planner/plans/7/')
        expect(page).not.toContain('Selling in Amamake')
        expect(mocks.ideas).not.toHaveBeenCalled()
    })

    test('without any, or when they cannot be read, the ships that sell show', async () => {
        expect(await text(await render(PlannerPage, '/industry/planner/', signed_in))).toContain('Selling in Amamake')
        mocks.plans.mockRejectedValue(new Error('down'))
        expect(await text(await render(PlannerPage, '/industry/planner/', signed_in))).toContain('Selling in Amamake')
        await render(PlannerPage, '/industry/planner/')
        expect(mocks.plans).toHaveBeenCalledTimes(2)
    })

    test('Plan it saves with a login, and opens the step-by-step planner without', async () => {
        const path = '/industry/planner/?type_id=22456'
        const member = await text(await render(PlannerPage, path, signed_in))
        expect(member).toContain('/partials/build_plan_component/')
        expect(member).not.toContain('/industry/orders/planner/')
        const guest = await html(PlannerPage, path)
        expect(guest).toContain('/industry/orders/planner/')
        expect(guest).not.toContain('/partials/build_plan_component/')
    })

    test('changing a saved plan leads back to its steps', async () => {
        const page = await text(await render(PlannerPage, '/industry/planner/?type_id=22456&plan=7', signed_in))
        expect(page).toContain('Update the plan')
        expect(page).toContain('name="plan" value="7"')
        expect(page).toContain('href="/industry/planner/plans/7/"')
    })

    test('saving goes to the plan; a new one and a changed one', async () => {
        const response = await post(SavePlanPartial, '/partials/build_plan_component/', { query: 'type_id=22456&quantity=20&location=amamake' }, signed)
        expect(response.headers.get('HX-Redirect')).toBe(PAGE)
        expect(toast(response)).toEqual({ text: 'Plan saved' })
        expect(mocks.save.mock.calls[0]).toMatchObject([TOKEN, { items: [{ type_id: 22456, quantity: 20 }], location: 'amamake' }, null])
        await post(SavePlanPartial, '/partials/build_plan_component/', { query: 'type_id=22456&plan=7' }, signed)
        expect(mocks.save.mock.calls[1][2]).toBe(7)
    })

    test('a plan that is not saved says why; nothing to save, or no login, saves nothing', async () => {
        mocks.save.mockRejectedValue(refused('You have 20 plans. Finish or delete one first'))
        const failed = await post(SavePlanPartial, '/partials/build_plan_component/', { query: 'type_id=5' }, signed)
        expect(failed.headers.get('HX-Redirect')).toBeNull()
        expect(toast(failed)).toMatchObject({ text: expect.stringContaining('You have 20 plans'), tone: 'failed' })
        mocks.save.mockClear()
        expect((await post(SavePlanPartial, '/partials/build_plan_component/', { query: '' }, signed)).status).toBe(404)
        expect((await post(SavePlanPartial, '/partials/build_plan_component/', { query: 'type_id=5' })).headers.get('HX-Redirect')).toContain('auth_init')
        expect(mocks.save).not.toHaveBeenCalled()
    })

    test('the page shows the step it is at, or the one asked for', async () => {
        const page = await text(await plan_page())
        expect(page).toContain('Buy 32 items in Jita')
        expect(page).toContain('type_id=22456&quantity=20&location=amamake&plan=7')
        expect(page).toContain('Delete plan')
        expect(mocks.plan).toHaveBeenLastCalledWith(TOKEN, 7, null)
        mocks.plan.mockResolvedValue(plan_stock)
        expect(await text(await plan_page())).toContain('2 from your stock')
        await plan_page(`${PAGE}?step=2`)
        expect(mocks.plan).toHaveBeenLastCalledWith(TOKEN, 7, 2)
    })

    test('a plan that is gone, one that cannot be read, and no login', async () => {
        mocks.plan.mockResolvedValue(null)
        expect(await text(await plan_page())).toContain('This plan is finished or deleted')
        mocks.plan.mockRejectedValue(new Error('down'))
        expect(await text(await plan_page())).toContain(STEP)
        expect((await plan_page(PAGE, {})).status).toBe(302)
    })

    test('a button moves the plan on, and the header follows', async () => {
        const response = await post(StepPartial, STEP, { stage: '1' }, signed)
        expect(mocks.change).toHaveBeenCalledWith(TOKEN, 7, { finished: false, stage: 1 })
        expect(response.headers.get('HX-Replace-Url')).toBe(PAGE)
        const page = await text(response)
        expect(page).toContain('Ship to Amamake')
        expect(page).toContain('hx-swap-oob="true"')
    })

    test('looking at a step, and picking who refines there', async () => {
        mocks.plan.mockResolvedValue({ ...plan_refine, stage: 4 })
        const looked = await render(StepPartial, `${STEP}&step=2`, signed_in)
        expect(mocks.plan).toHaveBeenLastCalledWith(TOKEN, 7, 2)
        expect(looked.headers.get('HX-Replace-Url')).toBe(`${PAGE}?step=2`)

        mocks.change.mockResolvedValue({ ...plan_ship, stage: 4 })
        expect(await text(await post(StepPartial, STEP, { refiner: '5', step: '2' }, signed))).toContain('Refine 3 ores')
        expect(mocks.change).toHaveBeenLastCalledWith(TOKEN, 7, { finished: false, refiner: 5 })
    })

    test('finished and deleted plans go back to the planner', async () => {
        const finished = await post(StepPartial, STEP, { finish: '1' }, signed)
        expect(finished.headers.get('HX-Redirect')).toBe('/industry/planner/')
        expect(toast(finished)).toEqual({ text: 'Plan finished' })
        expect(mocks.remove).not.toHaveBeenCalled()
        const deleted = await post(StepPartial, `${STEP}&delete=1`, {}, signed)
        expect(deleted.headers.get('HX-Redirect')).toBe('/industry/planner/')
        expect(toast(deleted)).toEqual({ text: 'Plan deleted' })
        expect(mocks.remove).toHaveBeenCalledWith(TOKEN, 7)
        // A link never deletes.
        mocks.remove.mockClear()
        await render(StepPartial, `${STEP}&delete=1`, signed_in)
        expect(mocks.remove).not.toHaveBeenCalled()
    })

    test('a change that fails leaves the step under a toast', async () => {
        mocks.change.mockRejectedValue(refused('They can\'t refine this. Pick someone else'))
        const response = await post(StepPartial, STEP, { refiner: '5' }, signed)
        expect(response.headers.get('HX-Reswap')).toBe('none')
        expect(toast(response)).toEqual({ text: "Your plan wasn't changed. They can't refine this. Pick someone else", tone: 'failed' })
        mocks.plan.mockResolvedValue(null)
        expect(toast(await render(StepPartial, STEP, signed_in))).toEqual({ text: 'This plan is finished or deleted', tone: 'failed' })
        expect((await render(StepPartial, '/partials/build_plan_step_component/', signed_in)).status).toBe(404)
        expect((await render(StepPartial, STEP)).status).toBe(302)
    })
})
