import { readFileSync, readdirSync, statSync } from 'node:fs'
import { can_manage_intel_tasks } from '@helpers/intel_tasks_access'
import { join, relative } from 'node:path'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@helpers/api.minmatar.org/gates', () => ({
    get_user_gates: vi.fn(),
}))

import { get_user_gates } from '@helpers/api.minmatar.org/gates'
import {
    ANONYMOUS_GATES,
    GATES,
    can,
    can_custom,
    gate_context_from,
    get_gates,
    reset_gate_mismatch_reporter,
    set_gate_mismatch_reporter,
    type GateContext,
    type GateKey,
    type GateMismatch,
} from '@helpers/gates'
import sitemap from '@json/sitemap.json'

const SRC = join(__dirname, '../../src')

function context(overrides: Partial<GateContext> = {}): GateContext {
    return {
        ...ANONYMOUS_GATES,
        user_id: 7,
        reported: new Set(),
        ...overrides,
    }
}

function token(payload: Record<string, unknown>) {
    const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString('base64url')
    return `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode(payload)}.signature`
}

function astro(cookie?: string) {
    return {
        cookies: {
            has: (name: string) => name === 'auth_token' && cookie !== undefined,
            get: (name: string) => (name === 'auth_token' && cookie !== undefined ? { value: cookie } : undefined),
        },
        locals: {} as Record<string, any>,
    }
}

function source_files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name)
        if (statSync(path).isDirectory()) return source_files(path)
        return /\.(astro|ts)$/.test(name) ? [path] : []
    })
}

/**
 * The inline checks this replaced, copied from the call sites. Legacy mode
 * must give the same answer for every superuser / permission combination.
 */
type Inline = (is_superuser: boolean, user_permissions: string[]) => boolean
const INLINE: Partial<Record<GateKey, Inline>> = {
    'fleets.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.view_evefleet'),
    'fleets.create': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.add_evefleet'),
    'fleets.delete': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.delete_evefleet'),
    'fleets.manage_any': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.manage_any_fleet'),
    'campaigns.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('campaigns.view_campaign'),
    'campaigns.enlist': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('campaigns.add_campaignenlistment'),
    'campaigns.create': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('campaigns.add_campaign'),
    'campaigns.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('campaigns.change_campaign'),
    'posts.create': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('posts.add_evepost'),
    'posts.tags.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('posts.change_evetag'),
    'reddit.approvals.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('reddit.change_redditpostchangerequest'),
    'structures.timers.correct': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('structures.change_evestructuretimer'),
    'fleets.npsi_sources.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.change_npsieventsource'),
    'help_tickets.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('help_tickets.change_helprequestcategory'),
    'srp.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('srp.view_evefleetshipreimbursement'),
    'srp.resolve': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('srp.add_evefleetshipreimbursement'),
    'srp.programs.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('srp.change_shipreimbursementprogram'),
    'fittings.admin': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fittings.change_evefitting'),
    'srp.process': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('srp.change_evefleetshipreimbursement'),
    'srp.process#strict': (_is_superuser, user_permissions) => user_permissions.includes('srp.change_evefleetshipreimbursement'),
    'structures.timers.view': (is_superuser, user_permissions) => !(!is_superuser && !user_permissions.includes('structures.view_evestructuretimer')),
    'structures.timers.view#strict': (_is_superuser, user_permissions) => user_permissions.includes('structures.view_evestructuretimer'),
    'structures.timers.manage': (is_superuser, user_permissions) => !(!is_superuser && !user_permissions.includes('structures.add_evestructuretimer')),
    'structures.timers.verify': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('structures.change_evestructuretimer'),
    'structures.timers.add_button': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('fleets.add_evefleet'),
    'moons.view': (is_superuser, user_permissions) => !(!is_superuser && !user_permissions.includes('moons.view_evemoon')),
    'universe.structures': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('structures.view_evestructure'),
    'moons.view#strict': (_is_superuser, user_permissions) => user_permissions.includes('moons.view_evemoon'),
    'moons.manage#strict': (_is_superuser, user_permissions) => user_permissions.includes('moons.add_evemoon'),
    // New gate (capital intel): legacy mode also reads the feature (or_feature).
    'intel.capitals': (is_superuser) => is_superuser,
    // New gate (#3875): legacy mode also reads the feature (or_feature).
    'intel.standings': (is_superuser) => is_superuser,
    'intel.affiliations': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('intel.change_intelaffiliation'),
    'intel.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('intel.view_intelreport'),
    'intel.report': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('intel.add_intelreport'),
    // New gates: legacy mode also reads the feature (or_feature).
    'intel.tasks': (is_superuser) => is_superuser,
    'intel.tasks.manage': (is_superuser) => is_superuser,
    'structures.locations.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('eveonline.change_evelocation'),
    'applications.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('applications.change_evecorporationapplication'),
    'characters.view_staff': (is_superuser, user_permissions) => !(!is_superuser && !user_permissions.includes('eveonline.view_evecharacter')),
    'corporations.members.view_all': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('eveonline.view_evecorporation'),
    'industry.order.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('industry.change_industryorder'),
    'surveys.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('surveys.change_surveycampaign'),
    'tasks.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('taskboard.change_taskrulesetting'),
    // Survey managers read results too (owner decision, 2026-12-07).
    'surveys.results.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('surveys.change_surveycampaign'),
    'campaigns.coordination': (is_superuser) => is_superuser,
    // New gates (#3607): submit also reads the feature (or_feature).
    'publishing.submit': (is_superuser) => is_superuser,
    'publishing.approve': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('publishing.approve_submission'),
    // Setup is its own gate (#3654): editors approve but don't connect accounts.
    'publishing.setup': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('publishing.manage_setup'),
    'learning.manage': (is_superuser, user_permissions) => is_superuser
        || user_permissions.includes('learning.change_certificate'),
    // The feature opens it for alliance pilots; without it only superusers.
    'learning.mentors': (is_superuser) => is_superuser,
    'skillsets.manage': (is_superuser, user_permissions) => is_superuser
        || user_permissions.includes('eveonline.change_eveskillset'),
    'creators.moderate': (is_superuser, user_permissions) => is_superuser
        || user_permissions.includes('creators.change_creatoraccount'),
    'learning.admin': (is_superuser, user_permissions) => is_superuser
        || user_permissions.includes('learning.change_certificate')
        || user_permissions.includes('learning.view_certificate'),
    'skillsets.admin': (is_superuser, user_permissions) => is_superuser
        || user_permissions.includes('eveonline.change_eveskillset')
        || user_permissions.includes('eveonline.view_eveskillset'),
    'tribes.roster.view': (is_superuser, user_permissions) => user_permissions.includes('eveonline.add_evecharactertag') || is_superuser,
    // New gate (#3002): the backend's own fallback, tribes.change_tribe or superuser.
    'tribes.structure.manage': (is_superuser, user_permissions) => user_permissions.includes('tribes.change_tribe') || is_superuser,
    'characters.readiness#strict': (_is_superuser, user_permissions) => user_permissions.includes('eveonline.add_evecharactertag'),
    'industry.industrialists.view': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('eveonline.add_evecharactertag'),
    'industry.industrialists.view#strict': (_is_superuser, user_permissions) => user_permissions.includes('eveonline.add_evecharactertag'),
    'notifications.push#strict': (_is_superuser, user_permissions) => user_permissions.includes('subscriptions.add_usersubscription'),
    'market.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('eveonline.change_evelocation'),
    'industry.loyalty.settings': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('industry.change_industryloyaltypoint'),
    'buyback.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('buyback.change_evebuybacksettings'),
    'freight.manage': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('freight.change_evefreightroute'),
    // New gate (#3371): legacy mode also reads the feature (or_feature).
    'freight.contracts.view_all': (is_superuser) => is_superuser,
    // New gate (#3883): only pilots whose character was added; legacy mode also reads the feature (or_feature).
    'freight.ships': (is_superuser) => is_superuser,
    // New gate (#3882): only pilots whose character was added; legacy mode also reads the feature (or_feature).
    'market.ship_orders': (is_superuser) => is_superuser,
    // New gate (#3880): superusers until a group is wired; legacy mode also reads the feature (or_feature).
    'idle_assets.view': (is_superuser) => is_superuser,
    'idle_assets.export': (is_superuser) => is_superuser,
    // New gate (FLT-18, 2026-12-07): legacy mode also reads the feature (or_feature).
    'market.fitting_buy_orders.create': (is_superuser) => is_superuser,
    // New gate (2026-12-30): legacy mode also reads the feature (or_feature).
    'market.contracts.view': (is_superuser) => is_superuser,
    // New gates: legacy mode also reads the feature (or_feature) for fleets.mail and agent.mcp.use.
    'fleets.mail': (is_superuser) => is_superuser,
    'agent.mcp.use': (is_superuser) => is_superuser,
    'tribes.configure': (is_superuser, user_permissions) => is_superuser || user_permissions.includes('tribes.change_tribegroup'),
    'esi_health.manage': (is_superuser) => is_superuser,
    'site.debug_pages': (is_superuser) => is_superuser,
    'characters.lookup': (is_superuser) => is_superuser,
    // PageFinder / PageBreadcrumbs: `if (user && user?.is_superuser)` showed every page.
    'site.all_pages': (is_superuser) => is_superuser,
    'corporations.affiliation.manage': (is_superuser, user_permissions) => user_permissions.includes('groups.change_affiliationtype') || is_superuser,
}

const ALL_LEGACY_PERMISSIONS = [...new Set(Object.values(GATES).flatMap((gate) => gate.legacy.perms ?? []))]

describe('gates manifest', () => {
    it('has an inline oracle for every non-custom gate', () => {
        const missing = (Object.keys(GATES) as GateKey[]).filter((gate) => !GATES[gate].legacy.custom && !INLINE[gate])
        expect(missing).toEqual([])
    })

    it('legacy mode answers exactly like the inline checks it replaced', () => {
        const permission_sets = [[], ...ALL_LEGACY_PERMISSIONS.map((perm) => [perm]), ALL_LEGACY_PERMISSIONS]
        for (const [gate, inline] of Object.entries(INLINE) as [GateKey, Inline][]) {
            for (const is_superuser of [false, true]) {
                for (const perms of permission_sets) {
                    const ctx = context({ is_superuser, legacy_permissions: perms })
                    expect(can(ctx, gate), `${gate} superuser=${is_superuser} perms=${perms}`).toBe(inline(is_superuser, perms))
                }
            }
        }
    })

    it('or_feature gates open in legacy mode for the feature alone, and nothing sharing the permission', () => {
        const chief = context({ features: ['structures.locations.manage'] })
        expect(can(chief, 'structures.locations.manage')).toBe(true)
        expect(can(chief, 'market.manage')).toBe(false)

        const hauler = context({ features: ['freight.contracts.view_all'] })
        expect(can(hauler, 'freight.contracts.view_all')).toBe(true)
        expect(can(context({}), 'freight.contracts.view_all')).toBe(false)

        expect(can(context({ features: ['freight.ships'] }), 'freight.ships')).toBe(true)
        expect(can(context({}), 'freight.ships')).toBe(false)

        expect(can(context({ features: ['market.ship_orders'] }), 'market.ship_orders')).toBe(true)
        expect(can(context({}), 'market.ship_orders')).toBe(false)

        expect(can(context({ features: ['idle_assets.view'] }), 'idle_assets.view')).toBe(true)
        expect(can(context({}), 'idle_assets.view')).toBe(false)

        const member = context({ features: ['market.fitting_buy_orders.create'] })
        expect(can(member, 'market.fitting_buy_orders.create')).toBe(true)
        expect(can(context({}), 'market.fitting_buy_orders.create')).toBe(false)

        const scout = context({ features: ['intel.tasks'] })
        expect(can(scout, 'intel.tasks')).toBe(true)
        expect(can(scout, 'intel.tasks.manage')).toBe(false)

        const commander = context({ features: ['intel.tasks.manage'] })
        expect(can(commander, 'intel.tasks.manage')).toBe(true)
        expect(can_manage_intel_tasks(commander)).toBe(true)
        const strategic = context({ features: ['fleets.manage_any'], legacy_permissions: ['fleets.manage_any_fleet'] })
        expect(can_manage_intel_tasks(strategic)).toBe(true)
        expect(can_manage_intel_tasks(scout)).toBe(false)
        expect(can(context({}), 'intel.tasks')).toBe(false)

        const fc = context({ features: ['intel.capitals'] })
        expect(can(fc, 'intel.capitals')).toBe(true)
        expect(can(context({}), 'intel.capitals')).toBe(false)
    })

    it('names a parity class on every gate that can differ from its feature', () => {
        for (const [key, gate] of Object.entries(GATES)) {
            if (key.endsWith('#strict')) expect(gate.parity, key).toBe('superuser_gain')
            if (gate.legacy.custom) expect(gate.parity, key).toBe('custom')
        }
    })

    it('every sitemap gate is a manifest gate', () => {
        const unknown = sitemap
            .map((page: any) => page.permissions?.gate)
            .filter((gate) => gate && !(gate in GATES))
        expect(unknown).toEqual([])
    })

    it('every gate used in src is a manifest gate', () => {
        const used = new Set<string>()
        for (const file of source_files(SRC)) {
            for (const match of readFileSync(file, 'utf8').matchAll(/can(?:_custom)?\(\s*\w+\s*,\s*'([^']+)'/g))
                used.add(match[1])
        }
        expect(used.size).toBeGreaterThan(20)
        expect([...used].filter((gate) => !(gate in GATES))).toEqual([])
    })

    it('no source file gates on Django permission strings any more', () => {
        const offenders = source_files(SRC)
            .filter((file) => !file.endsWith('helpers/gates.ts'))
            .filter((file) => /get_user_permissions|user_permissions|permissions\.includes\(/.test(readFileSync(file, 'utf8')))
            .map((file) => relative(SRC, file))
        expect(offenders).toEqual([])
    })
})

describe('can()', () => {
    afterEach(() => reset_gate_mismatch_reporter())

    it('denies everything to anonymous visitors', () => {
        for (const gate of Object.keys(GATES) as GateKey[]) {
            if (GATES[gate].legacy.custom) continue
            expect(can(ANONYMOUS_GATES, gate), gate).toBe(false)
        }
    })

    it('features mode follows the feature, not the legacy permission', () => {
        const ctx = context({
            gate_source: 'features',
            is_superuser: true,
            legacy_permissions: ['fleets.view_evefleet'],
            features: ['campaigns.view'],
        })
        expect(can(ctx, 'fleets.view')).toBe(false)
        expect(can(ctx, 'campaigns.view')).toBe(true)
        // Variants share their feature.
        expect(can(context({ gate_source: 'features', features: ['moons.view'] }), 'moons.view#strict')).toBe(true)
    })

    it('shadow mode acts on legacy and reports each disagreement once', () => {
        const reports: GateMismatch[] = []
        set_gate_mismatch_reporter((report) => reports.push(report))
        const ctx = context({
            gate_source: 'shadow',
            legacy_permissions: ['fleets.view_evefleet'],
            features: ['campaigns.view'],
        })

        expect(can(ctx, 'fleets.view')).toBe(true)
        expect(can(ctx, 'fleets.view')).toBe(true)
        expect(can(ctx, 'campaigns.view')).toBe(false)
        expect(can(ctx, 'posts.create')).toBe(false)

        expect(reports).toEqual([
            { gate: 'fleets.view', feature: 'fleets.view', user_id: 7, legacy: true, feature_allows: false },
            { gate: 'campaigns.view', feature: 'campaigns.view', user_id: 7, legacy: false, feature_allows: true },
        ])
    })

    it('legacy mode never reports', () => {
        const reporter = vi.fn()
        set_gate_mismatch_reporter(reporter)
        can(context({ features: ['fleets.view'] }), 'fleets.view')
        expect(reporter).not.toHaveBeenCalled()
    })

    it('refuses custom gates', () => {
        expect(() => can(context(), 'content.manage')).toThrow(/can_custom/)
    })
})

describe('can_custom()', () => {
    it('uses the supplied legacy check in legacy mode', async () => {
        expect(await can_custom(context(), 'content.manage', async () => true)).toBe(true)
        expect(await can_custom(context({ features: ['content.manage'] }), 'content.manage', async () => false)).toBe(false)
    })

    it('skips the legacy check in features mode', async () => {
        const legacy_check = vi.fn(async () => true)
        expect(await can_custom(context({ gate_source: 'features' }), 'content.manage', legacy_check)).toBe(false)
        expect(legacy_check).not.toHaveBeenCalled()
    })
})

describe('get_gates()', () => {
    afterEach(() => vi.mocked(get_user_gates).mockReset())

    it('does not call the API without a session', async () => {
        expect(await get_gates(astro())).toBe(ANONYMOUS_GATES)
        expect(get_user_gates).not.toHaveBeenCalled()
    })

    it('fetches once per request', async () => {
        vi.mocked(get_user_gates).mockResolvedValue({
            features: ['fleets.view'],
            legacy: { permissions: ['fleets.view_evefleet'], is_superuser: true },
            gate_source: 'shadow',
            is_alliance_member: true, led_corporations: [], led_tribe_groups: [],
        })
        const request = astro(token({ user_id: 3, username: 'pilot', is_superuser: false }))

        const [first, second] = await Promise.all([get_gates(request), get_gates(request)])

        expect(first).toBe(second)
        expect(get_user_gates).toHaveBeenCalledTimes(1)
        expect(first.features).toEqual(['fleets.view'])
        expect(first.legacy_permissions).toEqual(['fleets.view_evefleet'])
        // The JWT claim, like the inline checks, not the live flag.
        expect(first.is_superuser).toBe(false)
        expect(first.gate_source).toBe('shadow')
        expect(first.is_alliance_member).toBe(true)
    })

    it('ignores the superuser claim when the API call fails: the token is unproven', async () => {
        vi.mocked(get_user_gates).mockRejectedValue(new Error('down'))
        vi.spyOn(console, 'log').mockImplementation(() => {})
        const ctx = await get_gates(astro(token({ user_id: 3, is_superuser: true })))

        expect(ctx.legacy_permissions).toEqual([])
        expect(ctx.gate_source).toBe('legacy')
        expect(ctx.is_superuser).toBe(false)
        expect(ctx.is_alliance_member).toBe(false)
        expect(can(ctx, 'fleets.view')).toBe(false)
    })

    it('treats an unreadable token as signed out', async () => {
        expect(await get_gates(astro('not-a-jwt'))).toBe(ANONYMOUS_GATES)
        expect(get_user_gates).not.toHaveBeenCalled()
    })

    it('falls back to legacy for an unknown gate source', () => {
        const ctx = gate_context_from(
            { user_id: 1, username: 'x', avatar: '', is_superuser: false, permissions: [] },
            { features: [], legacy: { permissions: [], is_superuser: false }, gate_source: 'nonsense' as any, is_alliance_member: true, led_corporations: [], led_tribe_groups: [] },
        )
        expect(ctx.gate_source).toBe('legacy')
    })

    it('carries the corporations and tribe groups the user leads, empty from an older API', () => {
        const user = { user_id: 1, username: 'x', avatar: '', is_superuser: false, permissions: [] }
        const legacy = { permissions: [], is_superuser: false }
        const led = [{ corporation_id: 98000001, name: 'Fosfo Test' }]
        const led_groups = [{ group_id: 4, tribe_id: 2, name: 'Dreads' }]

        const context = gate_context_from(user, { features: [], legacy, gate_source: 'legacy', is_alliance_member: false, led_corporations: led, led_tribe_groups: led_groups })
        expect(context.led_corporations).toEqual(led)
        expect(context.led_tribe_groups).toEqual(led_groups)
        expect(gate_context_from(user, { features: [], legacy, gate_source: 'legacy' } as any).led_tribe_groups).toEqual([])
        expect(gate_context_from(user, { features: [], legacy, gate_source: 'legacy' } as any).led_corporations).toEqual([])
        expect(ANONYMOUS_GATES.led_corporations).toEqual([])
    })

    describe('a token the API did not vouch for', () => {
        const forged = { user_id: 1, username: 'x', avatar: '', is_superuser: true, permissions: [] }

        it('grants no superuser gate when the gates call failed', () => {
            const ctx = gate_context_from(forged, null)
            expect(ctx.is_superuser).toBe(false)
            expect(can(ctx, 'fleets.create')).toBe(false)
        })

        it('does not pass a superuser gate when the gates call is rejected', async () => {
            vi.mocked(get_user_gates).mockRejectedValueOnce(new Error('401'))
            vi.spyOn(console, 'log').mockImplementation(() => {})
            const ctx = await get_gates(astro(token({ user_id: 1, username: 'x', is_superuser: true })))
            expect(can(ctx, 'fleets.create')).toBe(false)
        })
    })
})
