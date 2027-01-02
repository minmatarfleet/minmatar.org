// @vitest-environment node
// What Universe, timers, feeds, scans, battle reports and the jump planner say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1, username: 'rin' } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request, api_status_is: request,
    api_response: async (...args: unknown[]) => Response.json(await request(...args)),
}))

import BattleReport from '@/pages/partials/brs_report_component.astro'
import Scan from '@/pages/partials/dscan_share_component.astro'
import JumpPlanner from '@/pages/partials/jump_planner_component.astro'
import Feeds from '@/pages/partials/npsi_sources_component.astro'
import AddTimer from '@/pages/partials/structure_timer_add_component.astro'
import Timers from '@/pages/partials/structure_timers_manage_component.astro'
import Moons from '@/pages/partials/universe_moon_report_component.astro'
import ReportStructure from '@/pages/partials/universe_structure_report_component.astro'
import Structures from '@/pages/partials/universe_structures_component.astro'

type Fields = Record<string, string>

async function post(component: any, query: string, form: Fields = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/?${query}`, { method: 'POST', body: new URLSearchParams(form) }),
    })
}
const events = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')
const toast = (response: Response) => events(response)['toast:show'] ?? null

/** Writes answer `changed` or the refusal. Reads answer from `reads` by a part of their address, or fail. */
const answers = (changed: unknown | Error = {}, reads: Record<string, unknown> = {}) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (options.method && options.method !== 'GET') {
            if (changed instanceof Error) throw changed
            return changed
        }
        const read = Object.keys(reads).find((part) => url.includes(part))
        if (!read) throw new Error('not asked here', { cause: 500 })
        return reads[read]
    })
const refused = new Error('Someone else is on it', { cause: 409 })

beforeEach(() => {
    request.mockReset()
    answers()
})

describe('Structures and moons', () => {
    const azbel = { id: 5, name: 'Azbel', state: 'unknown', source: 'reported', condition: '', is_target: false, system_name: 'Amamake', type_name: 'Azbel', type_id: 35826 }

    test.each<[string, Fields]>([
        ['Azbel confirmed', { action: 'confirm' }],
        ['Azbel saved', { action: 'visibility', visibility: 'alliance' }],
        ['Azbel is a target', { action: 'target', note: 'Kill it' }],
        ['Azbel is no longer a target', { action: 'untarget' }],
    ])('%s', async (text, form) => {
        answers({}, { '/structures': { structures: [azbel] } })
        expect(toast(await post(Structures, '', { structure_id: '5', ...form }))).toEqual({ text })
    })

    test('a change that is refused is a red toast that says why', async () => {
        answers(refused, { '/structures': { structures: [azbel] } })
        expect(toast(await post(Structures, '', { structure_id: '5', action: 'confirm' })))
            .toEqual({ text: 'The structure wasn’t changed. Someone else is on it', tone: 'failed' })
    })

    const report = { go: 'send', type_id: '35826', system_name: 'Amamake', name: 'Azbel', corporation_name: 'Ember Forge', reinforce_hour: '19' }

    test('a reported structure closes the pop-up on an empty first step', async () => {
        const response = await post(ReportStructure, '', report)
        expect(toast(response)).toEqual({ text: 'Report added' })
        const html = await response.text()
        expect(html).toContain('setTimeout(')
        expect(html).not.toContain('Ember Forge')
        expect(toast(await post(ReportStructure, '', { ...report, campaign_slug: 'war' }))).toEqual({ text: 'Report added to the campaign' })
    })

    test('a report that is refused keeps what was entered', async () => {
        answers(refused)
        const response = await post(ReportStructure, '', report)
        expect(toast(response)).toBeNull()
        const html = await response.text()
        expect(html).toContain('Someone else is on it')
        expect(html).toContain('Ember Forge')
        expect(html).not.toContain('setTimeout(')
    })

    test('a cleared drill closes the pop-up and reads the moons again', async () => {
        const response = await post(ReportStructure, '', { go: 'clear', can_clear_drill: '1', moon_id: '8', moons_list_url: '/partials/universe_moons_component/' })
        expect(toast(response)).toEqual({ text: 'Drill cleared' })
        expect(await response.text()).toContain('hx-get="/partials/universe_moons_component/"')
    })

    test('a moon scan is counted; the part that was refused stays in the pop-up', async () => {
        answers({ moons_added: 3, moons_ignored: 2, errors: [] })
        const done = await post(Moons, '', { paste: 'scan' })
        expect(toast(done)).toEqual({ text: 'Moons reported: 3 new, 2 updated' })
        expect(await done.text()).toContain('setTimeout(')
        answers({ moons_added: 1, moons_ignored: 0, errors: ['Line 4 is not a moon'] })
        const partly = await post(Moons, '', { paste: 'scan' })
        expect(toast(partly)).toBeNull()
        const html = await partly.text()
        expect(html).toContain('Moons reported: 1 new, 0 updated')
        expect(html).toContain('Line 4 is not a moon')
        expect(html).not.toContain('setTimeout(')
    })
})

describe('Timers', () => {
    const timer = { id: 9, name: 'Gate Keep', system_name: 'Kourmonen', corporation_name: 'Ember Forge', alliance_name: null, state: 'armor', type: 'fortizar', timer: '2027-02-01T10:00:00Z' }
    const typed = { go: 'send', structure_type: 'fortizar', state: 'armor', system_name: 'Kourmonen', name: 'Gate Keep', timer: timer.timer, corporation_name: 'Ember Forge' }

    test('an added timer closes the pop-up and the board reads again', async () => {
        answers({ id: 9 })
        const response = await post(AddTimer, '', typed)
        expect(events(response)).toEqual({ 'structure-timers-changed': true, 'toast:show': { text: 'Timer added' } })
        const html = await response.text()
        expect(html).toContain('setTimeout(')
        expect(html).not.toContain('Gate Keep')
    })

    test('a timer added but not verified says so, without Try again', async () => {
        request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
            if (options.method === 'POST' && !url.includes('verify')) return { id: 9 }
            throw refused
        })
        expect(toast(await post(AddTimer, '', { ...typed, verify_timer: 'on' })))
            .toEqual({ text: 'Timer added, but not verified. Someone else is on it', tone: 'failed' })
    })

    test.each([
        ['Gate Keep saved', 'update'],
        ['Gate Keep verified', 'verify'],
        ['Gate Keep deleted', 'delete'],
    ])('%s', async (text, action) => {
        answers(timer, { '/timers': [timer] })
        expect(toast(await post(Timers, 'part=row&id=9', { ...typed, type: 'fortizar', action, reason: 'Repaired' }))).toEqual({ text })
    })

    test('a correction that is refused says why in the form', async () => {
        answers(refused, { '/timers': [timer] })
        const response = await post(Timers, 'part=row&id=9', { ...typed, type: 'fortizar', action: 'update' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Someone else is on it')
    })
})

describe('Feeds, scans, battle reports and the jump planner', () => {
    test('a feed is added or saved by name; its switch says nothing', async () => {
        const listing = { sources: [], audiences: [], feed_timeout_seconds: 15 }
        answers({ id: 3 }, { events: [], sources: listing })
        const form = { name: 'Spectre Fleet', feed_url: 'https://example.org/feed.ics', fc_character_name: 'Runa Sted' }
        expect(toast(await post(Feeds, 'part=create', form))).toEqual({ text: 'Spectre Fleet added' })
        expect(toast(await post(Feeds, 'part=row&id=3', form))).toEqual({ text: 'Spectre Fleet saved' })
        expect(toast(await post(Feeds, 'part=toggle&id=3', { enabled: 'on' }))).toBeNull()
        answers(refused, { events: [], sources: listing })
        expect(toast(await post(Feeds, 'part=create', form))).toBeNull()
    })

    test('a shared scan says so on the page it opens; a refused one under the button', async () => {
        answers({ report_id: 'abc' })
        expect(toast(await post(Scan, '', { text: 'scan', kind: 'dscan' }))).toEqual({ text: 'Scan shared' })
        answers(refused)
        const response = await post(Scan, '', { text: 'scan' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Someone else is on it')
    })

    const fight = { slug: 'abc', title: 'Gate fight', systems: [{ name: 'Amamake' }], status: 'ready', visibility: 'public', start: '2026-12-20T18:00:00Z', end: '2026-12-20T18:30:00Z', minutes: 30, pilots: 12, isk_destroyed: 1, description: '', can_manage: true, incomplete: false, error: '', killmails: [], sides: [], fights: [] }

    test('a battle report is saved or deleted; moving a group shows itself', async () => {
        answers(fight)
        expect(toast(await post(BattleReport, 'slug=abc&action=edit', { title: 'Gate fight' }))).toEqual({ text: 'Battle report saved' })
        const renamed = await post(BattleReport, 'slug=abc&action=edit&shown=Old', { title: 'Gate fight' })
        expect(renamed.headers.get('HX-Refresh')).toBe('true')
        expect(toast(renamed)).toEqual({ text: 'Battle report saved' })
        expect(toast(await post(BattleReport, 'slug=abc&action=move', { group: '1', side: '0' }))).toBeNull()
        const gone = await post(BattleReport, 'slug=abc&action=delete')
        expect(gone.headers.get('HX-Redirect')).toBe('/brs/')
        expect(toast(gone)).toEqual({ text: 'Battle report deleted' })
    })

    test('a battle report that was not changed or deleted is a red toast over the report', async () => {
        answers(new Error('down', { cause: 500 }), { '/brs': fight })
        for (const [action, text] of [['rebuild', 'The report wasn’t changed'], ['delete', 'The report wasn’t deleted']])
            expect(toast(await post(BattleReport, `slug=abc&action=${action}`))).toMatchObject({ text, tone: 'failed', action: { repeat: true } })
    })

    test('asking for cynos and taking it back are said; watching shows in the page', async () => {
        for (const [action, said] of [['ask', { text: 'Cyno pilots asked' }], ['take_back', { text: 'Ask taken back' }], ['watch', null]])
            expect(toast(await post(JumpPlanner, 'ship=1', { action: action as string, ask_id: '4' }))).toEqual(said)
        answers(refused)
        expect(toast(await post(JumpPlanner, 'ship=1', { action: 'ask' }))).toEqual({ text: 'That didn’t work. Someone else is on it', tone: 'failed' })
    })
})
