// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
//
// Edge cases of the empty states: signed out, failed loads, one row present,
// and search text or names that look like replacement patterns or markup.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const mocks = vi.hoisted(() => ({
    orders: [] as any[],
    srps: [] as any[],
    fitting_orders: [] as any[],
    fitting_orders_options: null as any,
    timers: [] as any[],
    logs: [] as any[],
    reports: [] as any[],
    down: false,
}))

const load = <T>(value: T) => {
    if (mocks.down) throw new Error('down')
    return value
}

vi.mock('@helpers/fetching/industry_orders_page', async (original) => ({
    ...(await original<any>()),
    load_industry_orders_page: async () => ({ orders_locations: mocks.orders, fetching_error: mocks.down ? new Error('down') : false, manufacturers: [] }),
}))
vi.mock('@helpers/onboarding/ordersRedirect', () => ({ should_redirect_to_orders_onboarding: async () => false }))
vi.mock('@helpers/onboarding/srpRedirect', () => ({ should_redirect_to_srp_onboarding: async () => false }))
vi.mock('@helpers/fetching/freights', async (original) => ({
    ...(await original<any>()),
    fetch_freight_contracts: async () => load([]),
    fetch_freight_history: async () => load({ items: [], total: 0, limit: 50, offset: 0, page: 1 }),
}))
vi.mock('@helpers/api.minmatar.org/freights', async (original) => ({
    ...(await original<any>()),
    get_characters_statistics: async () => [],
    get_contracts_stats: async () => ({}),
}))
vi.mock('@helpers/fetching/srp', async (original) => ({
    ...(await original<any>()),
    fetch_srps: async () => load({ ship_types: [], fleets_srps: mocks.srps }),
}))
vi.mock('@helpers/api.minmatar.org/srp', async (original) => ({
    ...(await original<any>()),
    get_srp_stats: async () => ({ pending_total: 0 }),
}))
vi.mock('@helpers/api.minmatar.org/fitting_buy_orders', async (original) => ({
    ...(await original<any>()),
    list_fitting_buy_orders: async (_token: string, options: any) => {
        mocks.fitting_orders_options = options
        return load(mocks.fitting_orders)
    },
}))
vi.mock('@helpers/api.minmatar.org/universe', async (original) => ({
    ...(await original<any>()),
    get_universe_timers: async () => load({ timers: mocks.timers, can_add: true }),
}))
vi.mock('@helpers/api.minmatar.org/combatlog', async (original) => ({
    ...(await original<any>()),
    get_saved_logs: async () => load(mocks.logs),
}))
vi.mock('@helpers/api.minmatar.org/brs', async (original) => ({
    ...(await original<any>()),
    get_battle_reports: async () => load(mocks.reports),
}))
vi.mock('@helpers/api.minmatar.org/surveys', async (original) => ({
    ...(await original<any>()),
    get_active_survey: async () => load({ campaign: null, has_responded: false }),
}))
vi.mock('@helpers/fetching/ships', async (original) => ({ ...(await original<any>()), fetch_fittings: async () => [] }))
vi.mock('@helpers/sde/ships', async (original) => ({ ...(await original<any>()), get_ships_meta: async () => [] }))

import OrdersPage from '@/pages/industry/orders.astro'
import OrdersHistoryPage from '@/pages/industry/orders/history.astro'
import FreightPartial from '@/pages/partials/freight_contracts_component.astro'
import FreightHistoryPartial from '@/pages/partials/freight_history_component.astro'
import QueuePage from '@/pages/ships/srp/queue.astro'
import FittingOrdersPage from '@/pages/market/fitting_orders/index.astro'
import TimersPartial from '@/pages/partials/universe_timers_component.astro'
import CombatLogPartial from '@/pages/partials/combatlog_list_component.astro'
import BattleReportsPage from '@/pages/brs/index.astro'
import SurveysPage from '@/pages/surveys/index.astro'
import FittingsPage from '@/pages/ships/fittings.astro'
import TribeGroupFleets from '@components/blocks/TribeGroupFleets.astro'
import MyTaskList from '@components/blocks/tasks/MyTaskList.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot' }).encode()}`
const FEATURES = ['srp.view', 'srp.process', 'structures.timers.view', 'fleets.view', 'market.fitting_buy_orders.create']

const FITTING_ORDER = {
    id: 41, status: 'open', owner_id: 5, owner_username: 'pilot', owner_character_id: 2001,
    owner_character_name: 'Rat Pilot', line_count: 0, ships: [], include_hull: true, jita_checked_at: null,
    created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z', is_owner: true,
}
const SRP = {
    id: 1, fleet_id: 9, combat_log_id: 0, not_tracked_in_fleet: false, external_killmail_link: 'https://zkillboard.com/kill/1/',
    status: 'pending', character_id: 2001, character_name: 'Rat Pilot', primary_character_id: 2001,
    primary_character_name: 'Rat Pilot', ship_type_id: 587, ship_name: 'Rifter', killmail_id: 1, amount: 1000,
    is_corp_ship: false, corporation_id: 1, corporation_name: 'Corp', comments: '', category: 'dps', ship_type: 'Frigate',
}
const ORDER_LOCATION = {
    location_id: 1, location_name: 'Homebase',
    orders: [{
        id: 3, created_at: '2026-12-01T00:00:00Z', needed_by: '2027-01-01', fulfilled_at: null, public_short_code: 'abc',
        character_id: 2001, character_name: 'Rat Pilot', location: { location_id: 1, location_name: 'Homebase' },
        items: [], assigned_to: [],
    }],
}

beforeEach(() => {
    Object.assign(mocks, {
        orders: [], srps: [], fitting_orders: [], fitting_orders_options: null, timers: [], logs: [], reports: [], down: false,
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

const pose = (name: string) => `/images/sneak/${name}.webp`

const decode = (text: string) => text
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(Number(code)))
    .replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')

/** Runs the no-match title's Alpine expression as the browser would, with what was typed. */
const no_match_title = (html: string, variable: string, typed: string) => {
    const expression = [...html.matchAll(/x-text="([^"]*)"/g)].map((match) => decode(match[1])).find((text) => text.includes('{query}'))
    expect(expression, 'no x-text with {query}').toBeDefined()
    return new Function(variable, `return ${expression}`)(typed)
}

const TYPED = `$& $' $$ "quoted" <b>x</b> {query}`

describe('empty state edges', () => {
    test('a no-match title shows the typed text literally in every list search', async () => {
        mocks.orders = [ORDER_LOCATION]
        mocks.fitting_orders = [FITTING_ORDER]
        mocks.srps = [{ fleet_id: 9, srps: [SRP] }]
        const searches = [
            [OrdersPage, '/industry/orders/', 'item_name_filter', 'No orders match'],
            [OrdersHistoryPage, '/industry/orders/history/', 'item_name_filter', 'No orders match'],
            [FittingOrdersPage, '/market/fitting_orders/', 'item_name_filter', 'No orders match'],
            [QueuePage, '/ships/srp/queue/', 'name_filter', 'No killmails match'],
            [FittingsPage, '/ships/fittings/', 'query', 'No fits match'],
        ] as const
        for (const [component, path, variable, start] of searches)
            expect(no_match_title(await render(component, path), variable, `  ${TYPED}  `), path).toBe(`${start} “${TYPED}”.`)
    })

    test('a tribe group name with replacement characters shows as written', async () => {
        const html = await render(TribeGroupFleets, '/', {
            props: { fleets: [], visibility: {}, doctrines: {}, group_id: 7, group_name: 'Cash $& Carry', show_members_only_note: false },
        })
        expect(decode(html)).toContain('No Cash $& Carry fleets scheduled.')
    })

    test('signed-out fitting orders ask to log in, with no empty state', async () => {
        const html = await render(FittingOrdersPage, '/market/fitting_orders/', { signed_in: false })
        expect(html).not.toContain('/images/sneak/')
        expect(html).toContain('Sign in')
    })

    test('fitting orders including completed ones say there are none yet', async () => {
        const html = await render(FittingOrdersPage, '/market/fitting_orders/?all=1')
        expect(mocks.fitting_orders_options.include_completed).toBe(true)
        expect(html).toContain(pose('basket'))
        expect(html).toContain('No orders yet.')
        expect(html).not.toContain('No open orders.')
        expect(html).not.toContain('x-model="item_name_filter"')
    })

    test('a failed load never shows an empty state', async () => {
        mocks.down = true
        for (const [component, path] of [
            [OrdersHistoryPage, '/industry/orders/history/'],
            [FreightPartial, '/partials/freight_contracts_component'],
            [FreightHistoryPartial, '/partials/freight_history_component?q=jita&page=2'],
            [QueuePage, '/ships/srp/queue/'],
            [FittingOrdersPage, '/market/fitting_orders/'],
            [TimersPartial, '/partials/universe_timers_component/'],
            [CombatLogPartial, '/partials/combatlog_list_component/'],
            [BattleReportsPage, '/brs/?mine=1'],
            [SurveysPage, '/surveys/'],
        ] as const) {
            const html = await render(component, path)
            expect(html, path).not.toContain('/images/sneak/')
            expect(html, path).toMatch(/\bdown\b|Could not load/)
        }
    })

    test('one order: the count and search are there, with no wrench or box', async () => {
        mocks.orders = [ORDER_LOCATION]
        for (const [page, path, name] of [[OrdersPage, '/industry/orders/', 'wrench'], [OrdersHistoryPage, '/industry/orders/history/', 'box']] as const) {
            const html = await render(page, path)
            expect(html, path).not.toContain(pose(name))
            expect(html, path).toContain('x-model="item_name_filter"')
            expect(html, path).toMatch(/Showing 1 [^<{]*Homebase/)
        }
    })

    test('one fitting order: the search and count are there, with no basket', async () => {
        mocks.fitting_orders = [FITTING_ORDER]
        const html = await render(FittingOrdersPage, '/market/fitting_orders/')
        expect(html).not.toContain(pose('basket'))
        expect(html).toContain('x-model="item_name_filter"')
        expect(html).toMatch(/Showing 1 /)
    })

    test('one killmail: the search and count are there, and nothing-waiting is hidden', async () => {
        mocks.srps = [{ fleet_id: 9, srps: [SRP] }]
        const html = await render(QueuePage, '/ships/srp/queue/')
        expect(html).toContain('x-model="name_filter"')
        expect(html).toMatch(/x-show="srps_count === 0" style="display: none;?"/)
        expect(html).not.toMatch(/id="killmails-text-oob"[^>]*display: none/)
    })

    test('tasks closed this week with none open: the empty state and the closed count', async () => {
        const closed = {
            id: 1, title: 'Done thing', body: '', kind: 'manual', weight: 'needs_you', status: 'done', when: '', due_date: null,
            opened_at: '2026-12-01T12:00:00Z', closed_at: '2026-12-21T12:00:00Z', close_note: '', snoozed_until: null,
            assignee: null, created_by: null, team_kind: '', team_id: null, team_role: '', team_label: '', link_url: '',
            link_label: '', project_id: null, project_name: '', stage: null, rule: '', recurrence: '', detail: '',
            waiting_on: '', comment_count: 0, thanked_by: [], still_needed: false, actions: [],
        }
        const board = {
            me: { user_id: 5, character_id: 2001, character_name: 'Rat Pilot' },
            paused: false, show_suggestions: true, can_assign: false, needs_you: 0, snoozed: 0,
            now: [], this_week: [], later: [], minute: [], up_for_grabs: [], closed_this_week: [closed], stopped: [],
        }
        const html = await render(MyTaskList, '/tasks/', { props: { board } })
        expect(html).toContain('Nothing waiting on you.')
        expect(html).toContain('You closed 1 this week.')

        const paused = await render(MyTaskList, '/tasks/', { props: { board: { ...board, paused: true, closed_this_week: [] } } })
        expect(paused).toContain('Your tasks are paused')
        expect(paused).toContain('tasks_preferences_component')
    })

    test('one timer, combat log or report leaves out the empty state', async () => {
        mocks.timers = [{ id: 1, at: new Date(Date.now() + 3_600_000).toISOString(), done: false, alliance_name: 'A', corporation_name: 'C', campaign_name: null, system_name: 'Amamake', structure_name: 'Keep', name: 'Keep', type: 'astrahus', state: 'armor' }]
        mocks.logs = [{ id: 1, fitting_id: 0, fleet_id: 0, uploaded_at: '2026-12-01T00:00:00Z' }]
        mocks.reports = [{ slug: 'x', title: 'Brawl', started_at: null, created_by_name: 'Rat', visibility: 'public', status: 'ready', isk_destroyed: 1 }]
        const timers = await render(TimersPartial, '/partials/universe_timers_component/')
        // The board keeps its empty state hidden: rows can leave while the page is open.
        expect(timers).toMatch(/<div x-show="empty" x-cloak/)
        expect(timers).toContain('id="timer-1"')
        for (const [component, path] of [[CombatLogPartial, '/partials/combatlog_list_component/'], [BattleReportsPage, '/brs/?mine=1']] as const)
            expect(await render(component, path), path).not.toContain('/images/sneak/')
    })
})
