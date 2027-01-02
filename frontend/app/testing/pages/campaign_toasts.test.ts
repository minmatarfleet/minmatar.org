// @vitest-environment node
// What Campaigns say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/campaign_access', async (original) => ({ ...await original<object>(), can_view_campaign: async () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import Settings from '@/pages/partials/campaign_settings_component.astro'
import Roles from '@/pages/partials/campaign_roles_component.astro'
import Discord from '@/pages/partials/campaign_discord_component.astro'
import Codes from '@/pages/partials/campaign_payout_codes_component.astro'
import Content from '@/pages/partials/campaign_content_component.astro'
import Publish from '@/pages/partials/campaign_publish_component.astro'
import Resume from '@/pages/partials/campaign_resume_component.astro'
import New from '@/pages/partials/campaign_new_component.astro'
import Battles from '@/pages/partials/campaign_battles_component.astro'
import War from '@/pages/partials/campaign_war_component.astro'

type Fields = Record<string, string>

async function ask(component: any, query: string, form?: Fields) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/?slug=auga${query}`, form ? { method: 'POST', body: new URLSearchParams(form) } : {}),
    })
}
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
const said = async (component: any, query: string, form?: Fields) => toast(await ask(component, query, form))?.text

const settings = {
    slug: 'auga', name: 'Auga', kind: 'faction_warfare', status: 'active', tagline: '', description_md: '', start_at: '2026-12-01', end_at: '2027-02-01',
    areas: [], systems: [], structures: [], daily_orders: [], phases: [], coordinators: [], coordinator_scopes: [],
    commander_order_text: 'Hold Auga', commander_order_is_draft: true,
    features: { theater: true, timers: true, structures: true, weekly_progress: true },
    parties: [{ id: 3, name: 'Ember Forge', side: 'ally', corporation_id: 98 }],
    doctrines: [{ id: 1, doctrine_id: 7, name: 'Shield Canes' }],
    fittings: [{ id: 2, fitting_id: 8, name: 'Breacher, Kite', enabled: true }],
    week_targets: [{ id: 4, kind: 'plexes', system: 'Auga', metric: 'plexes', progress: 2, target: 20, proposed: true }],
}
const roles = { can_change: true, can_map: false, roles: [], discord_roles: [] }
const link = { id: 1, guild_id: '222', guild_name: 'Allied', linked_by: 'Rin', channels: [], last_posted_at: null, post_failed: false, intel_channel_id: '9' }
const facets = { alliances: [], systems: [], size: {}, show: {} }

function read(path: string): unknown {
    if (path.endsWith('/settings')) return settings
    if (path.endsWith('/choices')) return { status: [], kind: [], goal: [], role: [], priority: [], site_kind: [{ value: 'complex', label: 'Complex' }] }
    if (path.endsWith('/coordination')) return { channels: [], servers: [], links: [link], guild_id: null }
    if (path.includes('/discord-links')) return [link]
    if (path.endsWith('/roles')) return roles
    if (path.includes('suggestions')) return { rows: [] }
    if (path.includes('/payout-codes')) return { codes: [{ event_code: 61, site_kind: 'complex', label: '', confirmed: true, confirmed_by: 'Rin', seen: 4, last_seen: null, sample_lp: 1 }], unmapped: [] }
    if (path.includes('/content')) return { attached: [], candidates: [], pinned_post_id: null }
    if (path.endsWith('/battles/stats')) return { battles: 0, isk_ours: 0, isk_all: 0, largest: [], days: [], facets }
    return []
}
const answers = (changed: unknown | Error = roles) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (!options.method || options.method === 'GET') return read(String(url).split('?')[0])
        if (changed instanceof Error) throw changed
        return changed
    })
const refused = new Error('Error changing campaign: Auga <b>is closed</b>', { cause: 403 })

beforeEach(() => void answers())

describe('Settings', () => {
    test.each<[string, string, Fields]>([
        ['Features saved', 'features', {}],
        ['General settings saved', 'basics', { name: 'Auga' }],
        ['Systems saved', 'systems', { op: 'save' }],
        ['Ember Forge removed', 'sides', { op: 'remove', party_id: '3', done_name: 'Ember Forge' }],
        ['Snuffed Out added', 'sides', { op: 'add_enemy', kind_enemy: 'alliance', alliance_id_enemy: '5', alliance_name_enemy: 'Snuffed Out' }],
        ['Runa Sted is a coordinator', 'coordinators', { op: 'invite', invite_role: 'coordinator', character_name: 'Runa Sted' }],
        ['Kael Oru is an FC', 'coordinators', { op: 'invite_discord', discord_user_id: '77', role_77: 'fc', done_name: 'Kael Oru' }],
        ['Runa Sted removed', 'coordinators', { op: 'remove_role', kind: 'fc', member_id: '4', done_name: 'Runa Sted' }],
        ['Runa Sted invited', 'coordinators', { op: 'invite_role', kind: 'fc', member_id: '4', done_name: 'Runa Sted' }],
        ['Coordinator access saved', 'coordinators', { op: 'scope', scope: 'timers' }],
        ['Shield Canes added', 'fittings', { op: 'add_doctrine', doctrine_id: '7' }],
        ['Breacher, Kite added', 'fittings', { op: 'add', fitting_id: '8' }],
        ['Breacher, Kite turned off', 'fittings', { op: 'toggle', row_id: '2', enabled: 'false', done_name: 'Breacher, Kite' }],
        ['Weekly targets saved', 'targets', { op: 'accept', target_4: '30' }],
        ['Weekly targets proposed', 'targets', { op: 'propose' }],
        ['Order drafted', 'order', { op: 'draft' }],
        ['Order published', 'order', { op: 'publish', text: 'Hold Auga' }],
        ['Discord channels saved', 'coordination', { guild_id: '1' }],
        ['Tool Corp removed', 'timer_api', { op: 'revoke', token_id: '3', done_name: 'Tool Corp' }],
    ])('%s', async (text, part, form) => {
        const response = await ask(Settings, `&part=${part}`, form)
        expect(toast(response)).toEqual({ text })
        expect(await response.text()).not.toContain('manage-saved')
    })

    test('a refused setting says why in the form, with no toast', async () => {
        answers(refused)
        const response = await ask(Settings, '&part=basics', { name: 'Auga' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Auga &lt;b&gt;is closed')
    })

    test('a system added to the table but not saved yet says nothing', async () => {
        expect(await said(Settings, '&part=systems', { add_system_id: '30002537', add_system_name: 'Amamake' })).toBeUndefined()
    })

    test('a system that was refused keeps its reason in its row, with no toast', async () => {
        answers(refused)
        const response = await ask(Settings, '&part=systems', { op: 'save', add_system_id: '30002537', add_system_name: 'Amamake' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('is closed')
    })

    test('a new timer token shows in the page, not in a toast', async () => {
        answers({ token: 'mft_secret' })
        const response = await ask(Settings, '&part=timer_api', { op: 'mint', party_id: '3', label: '' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('mft_secret')
    })

    test('coming back from Discord says so once, in a toast', async () => {
        const response = await ask(Settings, '&part=coordination&discord_bot=connected')
        expect(toast(response)).toEqual({ text: 'Discord bot updated' })
        expect(await response.text()).not.toContain('Discord bot updated')
    })
})

describe('Roles, Discord, payout codes and posts', () => {
    test.each<[string, any, string, Fields]>([
        ['Runa Sted is a diplomat', Roles, '', { op: 'add', kind: 'diplomat', character_name: 'Runa Sted' }],
        ['Runa Sted removed', Roles, '', { op: 'remove', kind: 'fc', member_id: '4', done_name: 'Runa Sted' }],
        ['Roles synced', Roles, '', { op: 'sync' }],
        ['Discord channels saved', Discord, '', { link_id: '1', link_intel_1: '9' }],
        ['Allied removed', Discord, '', { op: 'remove', link_id: '1', done_name: 'Allied' }],
        ['Code saved', Codes, '&part=row&code=61', { site_kind: 'complex', confirmed: 'on' }],
        ['Post featured', Content, '', { op: 'attach', post_id: '5' }],
        ['Post removed', Content, '', { op: 'detach', post_id: '5' }],
        ['Campaign published', Publish, '', {}],
        ['Campaign resumed', Resume, '', {}],
    ])('%s', async (text, component, query, form) => {
        expect(await said(component, query, form)).toBe(text)
    })

    test('an unknown role gives nobody anything', async () => {
        expect(await said(Roles, '', { op: 'add', kind: 'emperor', character_name: 'Runa Sted' })).toBeUndefined()
    })

    test('a server just added asks for its channels in the page; one that was changed is a toast', async () => {
        expect(await said(Discord, '&discord_bot=connected')).toBe('Discord bot updated')
        request.mockImplementation(async () => [{ ...link, intel_channel_id: null }])
        const response = await ask(Discord, '&discord_bot=connected')
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Pick its channels')
    })

    test('a new campaign says so on the page it opens', async () => {
        answers({ slug: 'kourmonen' })
        const response = await ask(New, '', { name: 'Kourmonen' })
        expect(response.headers.get('HX-Redirect')).toContain('/campaigns/kourmonen/')
        expect(toast(response).text).toBe('Campaign created')
    })

    test.each<[string, any]>([
        ['The campaign wasn’t published', Publish],
        ['The campaign wasn’t resumed', Resume],
    ])('%s', async (text, component) => {
        answers(new Error('down', { cause: 500 }))
        const response = await ask(component, '', {})
        expect(toast(response)).toMatchObject({ text, tone: 'failed', action: { repeat: true } })
        expect(response.headers.get('HX-Reswap')).toBe('none')
        expect(response.headers.get('HX-Refresh')).toBeNull()
    })
})

describe('Battle reports', () => {
    test.each<[string, any, string, Fields]>([
        ['Report added. Kills arrive in a few minutes', Battles, '', { url: 'https://br.evetools.org/br/1' }],
        ['Report added. Kills arrive in a few minutes', War, '', { url: 'https://br.evetools.org/br/1' }],
        ['Report removed', Battles, '&op=remove_report&battle_id=3', {}],
    ])('%s', async (text, component, query, form) => {
        expect(await said(component, query, form)).toBe(text)
    })

    test.each<[string, any, string]>([
        ['a link refused on Activity says why in the pop-up', Battles, '#campaign-battles-report-error'],
        ['a link refused on the Overview says why in the pop-up', War, '#campaign-war-report-error'],
    ])('%s', async (_, component, error_line) => {
        answers(refused)
        const response = await ask(component, '', { url: 'https://example.com' })
        expect(toast(response)).toBeNull()
        expect(response.headers.get('HX-Retarget')).toBe(error_line)
        expect(await response.text()).toBe('Auga &lt;b&gt;is closed&lt;/b&gt;')
    })

    test('a report that could not be removed is a red toast', async () => {
        answers(refused)
        const response = await ask(Battles, '&op=remove_report&battle_id=3', {})
        expect(toast(response)).toMatchObject({ text: 'The report wasn’t removed. Auga <b>is closed</b>', tone: 'failed' })
    })
})
