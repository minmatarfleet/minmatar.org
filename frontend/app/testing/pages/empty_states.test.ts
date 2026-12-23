// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
//
// A page or tab with nothing in it says so with a Sneak pose, one line and at
// most one button, and hides what has nothing to work on (counts, search).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const mocks = vi.hoisted(() => ({
    orders: [] as any[],
    orders_error: false as Error | false,
    contracts: [] as any[],
    srps: [] as any[],
    fitting_orders: [] as any[],
    timers: { timers: [] as any[], can_add: true },
    logs: [] as any[],
    reports: [] as any[],
    fittings_error: false,
}))

vi.mock('@helpers/fetching/industry_orders_page', async (original) => ({
    ...(await original<any>()),
    load_industry_orders_page: async () => ({ orders_locations: mocks.orders, fetching_error: mocks.orders_error, manufacturers: [] }),
}))
vi.mock('@helpers/onboarding/ordersRedirect', () => ({ should_redirect_to_orders_onboarding: async () => false }))
vi.mock('@helpers/onboarding/srpRedirect', () => ({ should_redirect_to_srp_onboarding: async () => false }))
vi.mock('@helpers/fetching/freights', async (original) => ({
    ...(await original<any>()),
    fetch_freight_contracts: async () => mocks.contracts,
    fetch_freight_history: async () => ({ items: [], total: 0, limit: 50, offset: 0, page: 1 }),
}))
vi.mock('@helpers/api.minmatar.org/freights', async (original) => ({
    ...(await original<any>()),
    get_characters_statistics: async () => [],
    get_contracts_stats: async () => ({}),
}))
vi.mock('@helpers/fetching/srp', async (original) => ({
    ...(await original<any>()),
    fetch_srps: async () => ({ ship_types: [], fleets_srps: mocks.srps }),
}))
vi.mock('@helpers/api.minmatar.org/srp', async (original) => ({
    ...(await original<any>()),
    get_srp_stats: async () => ({ pending_total: 0 }),
}))
vi.mock('@helpers/api.minmatar.org/fitting_buy_orders', async (original) => ({
    ...(await original<any>()),
    list_fitting_buy_orders: async () => mocks.fitting_orders,
}))
vi.mock('@helpers/api.minmatar.org/universe', async (original) => ({
    ...(await original<any>()),
    get_universe_timers: async () => mocks.timers,
}))
vi.mock('@helpers/api.minmatar.org/combatlog', async (original) => ({
    ...(await original<any>()),
    get_saved_logs: async () => mocks.logs,
}))
vi.mock('@helpers/api.minmatar.org/brs', async (original) => ({
    ...(await original<any>()),
    get_battle_reports: async () => mocks.reports,
}))
vi.mock('@helpers/api.minmatar.org/surveys', async (original) => ({
    ...(await original<any>()),
    get_active_survey: async () => ({ campaign: null, has_responded: false }),
}))
vi.mock('@helpers/fetching/ships', async (original) => ({
    ...(await original<any>()),
    fetch_fittings: async () => {
        if (mocks.fittings_error) throw new Error('down')
        return []
    },
}))
vi.mock('@helpers/sde/ships', async (original) => ({ ...(await original<any>()), get_ships_meta: async () => [] }))

import OrdersPage from '@/pages/industry/orders.astro'
import OrdersHistoryPage from '@/pages/industry/orders/history.astro'
import FreightPartial from '@/pages/partials/freight_contracts_component.astro'
import FreightHistoryPartial from '@/pages/partials/freight_history_component.astro'
import KillmailsPage from '@/pages/ships/srp/killmails.astro'
import FittingOrdersPage from '@/pages/market/fitting_orders/index.astro'
import TimersPartial from '@/pages/partials/universe_timers_component.astro'
import CombatLogPage from '@/pages/intel/combatlog.astro'
import CombatLogPartial from '@/pages/partials/combatlog_list_component.astro'
import BattleReportsPage from '@/pages/brs/index.astro'
import SurveysPage from '@/pages/surveys/index.astro'
import FittingsPage from '@/pages/ships/fittings.astro'
import CampaignList from '@components/blocks/CampaignList.astro'
import TribeGroupFleets from '@components/blocks/TribeGroupFleets.astro'
import OrdersTable from '@components/blocks/OrdersTable.astro'
import MembershipWorkspace from '@components/blocks/MembershipWorkspace.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot', is_superuser: true }).encode()}`
const FEATURES = ['srp.view', 'srp.process', 'structures.timers.view', 'fleets.view', 'market.fitting_buy_orders.create']

beforeEach(() => {
    Object.assign(mocks, {
        orders: [], orders_error: false, contracts: [], srps: [], fitting_orders: [],
        timers: { timers: [], can_add: true }, logs: [], reports: [], fittings_error: false,
    })
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => String(input).includes('/api/users/me/gates')
        ? new Response(JSON.stringify({ features: FEATURES, legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }))
        : /\/api\/(fittings|v3\/fleets|fleets)/.test(String(input))
            ? new Response('[]')
            : new Response('{}', { status: 404 })))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path = '/', { props = {}, signed_in = true } = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(component, {
        props,
        request: new Request(`http://localhost${path}`, { headers: signed_in ? { cookie: AUTH } : {} }),
    })
    return response.text()
}

/** The empty state's own markup, so page chrome can't satisfy a check. */
const empty = (html: string, pose: string) => {
    const at = html.indexOf(`/images/sneak/${pose}.webp`)
    expect(at, `no ${pose} pose on the page`).toBeGreaterThan(-1)
    return html.slice(at, at + 1800)
}

describe('nothing on the page', () => {
    test('Orders: plan a build, with no count, lead or search', async () => {
        const html = await render(OrdersPage, '/industry/orders/')
        const block = empty(html, 'wrench')
        expect(block).toContain('No open orders.')
        expect(block).toContain('href="/industry/planner/"')
        expect(html).not.toContain('x-model="item_name_filter"')
        expect(html).not.toContain('What our fleet')
    })

    test('Orders: a failed load keeps the search and is not called empty', async () => {
        mocks.orders_error = new Error('down')
        const html = await render(OrdersPage, '/industry/orders/')
        expect(html).toContain('x-model="item_name_filter"')
        expect(html).not.toContain('/images/sneak/')
    })

    test('Orders history: back to the open orders', async () => {
        const block = empty(await render(OrdersHistoryPage, '/industry/orders/history/'), 'box')
        expect(block).toContain('No past orders.')
        expect(block).toContain('href="/industry/orders/"')
    })

    test('Freight contracts: price a delivery or see past ones, with no zero stats', async () => {
        const html = await render(FreightPartial, '/partials/freight_contracts_component')
        const block = empty(html, 'duck')
        expect(block).toContain('No open contracts.')
        expect(block).toContain('href="/market/freight/calculator/"')
        expect(block).toContain('href="/market/freight/contracts/history/"')
        expect(html).not.toContain('Active haulers')
    })

    test('Freight contracts: signed out still asks to log in', async () => {
        const html = await render(FreightPartial, '/partials/freight_contracts_component', { signed_in: false })
        expect(html).not.toContain('/images/sneak/')
        expect(html).toContain('Log in')
    })

    test('Freight history: a plain line', async () => {
        const html = await render(FreightHistoryPartial, '/partials/freight_history_component')
        expect(html).toContain('No finished freight contracts')
        expect(html).not.toContain('/images/sneak/')
    })

    test('SRP killmails: nothing waiting, with no search', async () => {
        const html = await render(KillmailsPage, '/ships/srp/killmails/')
        expect(empty(html, 'coins')).toContain('No killmails waiting.')
        expect(html).not.toContain('x-model="name_filter"')
    })

    test('Fitting orders: one Create order button, in the header', async () => {
        const html = await render(FittingOrdersPage, '/market/fitting_orders/')
        expect(empty(html, 'basket')).toContain('No open orders.')
        expect(html.split('href="/market/fitting_orders/new/"').length - 1).toBe(1)
    })

    test('Universe timers: past timers and Add timer, with no filters or search', async () => {
        const html = await render(TimersPartial, '/partials/universe_timers_component/')
        const block = empty(html, 'clock')
        expect(block).toContain('No timers this week.')
        expect(block).toContain('href="/intel/timers/history/"')
        expect(html).toContain('Add timer')
        expect(html).not.toContain('universe-timers-search')
        expect(html).not.toContain('universe-timers-view')
    })

    test('Combat logs: the page and its partial say the same', async () => {
        for (const [component, path] of [[CombatLogPage, '/intel/combatlog/'], [CombatLogPartial, '/partials/combatlog_list_component/']] as const)
            expect(empty(await render(component, path), 'lens')).toContain('No combat logs yet.')
    })

    test('My battle reports: New report stays the only button', async () => {
        const html = await render(BattleReportsPage, '/brs/?mine=1')
        expect(empty(html, 'camera')).toContain('You have no reports yet.')
        expect(html.split('href="/brs/new/"').length - 1).toBe(1)
    })

    test('Survey: none open', async () => {
        expect(empty(await render(SurveysPage, '/surveys/'), 'pencil')).toContain('No survey open.')
    })

    test('Campaigns: none running or upcoming leaves out both headings', async () => {
        const html = await render(CampaignList, '/', { props: { campaigns: [], retrospectives: [] } })
        expect(empty(html, 'flag')).toContain('No campaign running.')
        expect(html).not.toContain('Live campaigns')
        expect(html).not.toContain('Upcoming campaigns')
        expect(html).toContain('Past campaigns')
    })

    test('Tribe group fleets: names the group and links its past fleets once', async () => {
        const html = await render(TribeGroupFleets, '/', {
            props: { fleets: [], visibility: {}, doctrines: {}, group_id: 7, group_name: 'Recon', show_members_only_note: false },
        })
        expect(empty(html, 'grass')).toContain('No Recon fleets scheduled.')
        expect(html.split('href="/fleets/history/?group=7"').length - 1).toBe(1)
    })

    test('Join requests: no filters or review pane, and the last decision still shows', async () => {
        const html = await render(MembershipWorkspace, '/', {
            props: {
                tribe_id: 1, group_id: 7, done: 'approved',
                data: { tab: 'requests', requests: [], members: [], selected_request: null, selected_member: null, tribe_group: { id: 7, name: 'Recon' }, done: null },
            },
        })
        expect(empty(html, 'clipboard')).toContain('No requests waiting.')
        expect(html).not.toContain('membership-filter-requests')
        expect(html).not.toContain('id="membership-review-requests"')
        expect(html).toContain('membership-filter-members')
    })
})

describe('a search with no match', () => {
    test('Orders: names the search and clears it', async () => {
        const html = await render(OrdersTable, '/', {
            props: { active_orders_locations: { location_name: 'Homebase', orders: [] }, non_active_orders_locations: [], is_history: false },
        })
        const block = empty(html, 'capacitor')
        expect(block).toContain('No orders match “{query}”.')
        expect(block).toContain('Clear search')
    })

    test('Orders: a station with no orders has no search to name or clear', async () => {
        const html = await render(OrdersTable, '/', {
            props: { active_orders_locations: { location_name: 'Homebase', orders: [] }, non_active_orders_locations: [], is_history: false },
        })
        expect(html).toContain('No open orders.')
        expect(html).toMatch(/x-show="item_name_filter\.trim\(\)"/)
    })

    test('Fittings: a search that finds nothing says what it looked for', async () => {
        const block = empty(await render(FittingsPage, '/ships/fittings/?q=zzz'), 'capacitor')
        expect(block).toContain('No fits match “zzz”.')
    })

    test('Fittings: an area without fits says so', async () => {
        const block = empty(await render(FittingsPage, '/ships/fittings/?area=structures'), 'wrench')
        expect(block).toContain('No structure fits yet.')
    })

    test('Fittings: a failed load is an error, not an empty search', async () => {
        mocks.fittings_error = true
        const html = await render(FittingsPage, '/ships/fittings/')
        expect(html).not.toContain('/images/sneak/')
        expect(html).toContain('Error fetching fittings')
    })
})
