// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
//
// The structure hitlist and observed condition on Universe > Structures:
// who sees what, the targets filter, and what each button sends to the API.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import { clear_gates_cache } from '@helpers/gates'
import StructuresPartial from '@/pages/partials/universe_structures_component.astro'

const COOKIE = `auth_token=${new jose.UnsecuredJWT({ user_id: 7, username: 'scout' }).encode()}`
const URL_PATH = 'http://localhost/partials/universe_structures_component/'

const PILOT = ['structures.view']
const SCOUT = [...PILOT, 'intel.tasks']
const FC = [...PILOT, 'fleets.manage_any']

const structure = (over: Record<string, unknown>) => ({
    id: 1,
    esi_structure_id: null,
    name: 'Amamake - Fort',
    type_id: 35832,
    type_name: 'Astrahus',
    system_id: 30002537,
    system_name: 'Amamake',
    corporation_id: null,
    corporation_name: 'Example Corp',
    alliance_name: '',
    affiliated_alliance_name: '',
    reinforce_hour: 19,
    state: 'unknown',
    state_timer_end: null,
    fitting: null,
    visibility: 'alliance',
    source: 'reported',
    reported_by: null,
    reported_at: null,
    last_confirmed_by: null,
    last_confirmed_at: null,
    can_change_visibility: false,
    is_target: false,
    target_note: '',
    targeted_by: null,
    targeted_at: null,
    condition: '',
    condition_by: null,
    condition_at: null,
    moon_id: null,
    moon_label: null,
    ...over,
})

const TARGET = structure({
    id: 1,
    is_target: true,
    target_note: 'Kill before the weekend',
    targeted_by: { character_id: 1, name: 'Example FC' },
    targeted_at: '2026-12-09T18:00:00Z',
})
const PLAIN = structure({ id: 2, name: 'Huola - Plain' })
const SEEN = structure({
    id: 3,
    name: 'Kamela - Dark',
    condition: 'low_power',
    condition_by: { character_id: 2, name: 'Example Scout' },
    condition_at: '2026-12-10T10:00:00Z',
})

let features: string[]
let rows: ReturnType<typeof structure>[]
let calls: { method: string, path: string, body: any }[]
let refusal: string | null

beforeEach(() => {
    features = SCOUT
    rows = [TARGET, PLAIN, SEEN]
    calls = []
    refusal = null
    clear_gates_cache()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string, init: RequestInit = {}) => {
        const url = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api'))
        const method = init.method ?? 'GET'
        if (url.pathname === '/api/users/me/gates')
            return new Response(JSON.stringify({ features, legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }))
        if (method === 'GET')
            return new Response(JSON.stringify({ structures: rows, can_report: true }))
        calls.push({ method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : null })
        return refusal
            ? new Response(JSON.stringify({ detail: refusal }), { status: 403 })
            : new Response(JSON.stringify(TARGET))
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const request = new Request(URL_PATH, {
        headers: { cookie: COOKIE },
        ...(form && { method: 'POST', body: new URLSearchParams(form) }),
    })
    const response = await container.renderToResponse(StructuresPartial, { request })
    const html = await response.text()
    const page = new Window().document
    page.body.innerHTML = html
    return { response, html, page }
}

const as = (allowed: string[]) => {
    features = allowed
    clear_gates_cache()
}
/** A structure's table body: its summary row and its detail. */
const row = (page: Window['document'], name: string) =>
    [...page.querySelectorAll('tbody')].find((body) => name_of(body) === name)!
const name_of = (body: ReturnType<Window['document']['querySelector']>) =>
    body?.querySelector('.manage-who__name')?.textContent
/** The table bodies a filter chip leaves on screen. */
const listed_under = (page: Window['document'], view: string) =>
    [...page.querySelectorAll('tbody[data-view]')].filter((body) => body.getAttribute('data-view')!.split(' ').includes(view))

test('a target shows its badge, note and who marked it', async () => {
    const { page } = await render()
    const target = row(page, 'Amamake - Fort')
    expect(target.querySelector('.manage-row')!.textContent).toContain('Target')
    expect(target.textContent).toContain('Kill before the weekend')
    expect(target.textContent).toContain('Example FC')
    expect(row(page, 'Huola - Plain').querySelector('.manage-row')!.textContent).not.toContain('Target')
})

test('an observed condition shows with who saw it', async () => {
    const { page } = await render()
    const seen = row(page, 'Kamela - Dark')
    expect(seen.querySelector('.manage-row')!.textContent).toContain('Low power')
    expect(seen.textContent).toContain('Example Scout')
})

test('marking and removing targets is only for intel task managers', async () => {
    for (const allowed of [PILOT, SCOUT]) {
        as(allowed)
        const { html } = await render()
        expect(html).not.toContain('Mark target')
        expect(html).not.toContain('Remove target')
    }
    as(FC)
    const { page } = await render()
    expect(row(page, 'Huola - Plain').textContent).toContain('Mark target')
    expect(row(page, 'Amamake - Fort').textContent).toContain('Edit target')
    expect(row(page, 'Amamake - Fort').textContent).toContain('Remove target')
    // The dialog is in a <template>, which selectors do not enter.
    expect(row(page, 'Amamake - Fort').innerHTML).toMatch(/<input[^>]*name="note" value="Kill before the weekend"/)
})

test('the condition control is only for pilots who work intel', async () => {
    as(PILOT)
    expect((await render()).html).not.toContain('Record condition')
    for (const allowed of [SCOUT, FC]) {
        as(allowed)
        expect((await render()).html).toContain('Record condition')
    }
})

test('the targets filter lists only targets, and only pilots who work intel get it', async () => {
    const { page } = await render()
    expect(page.querySelectorAll('input[value="targets"]').length).toBe(1)
    expect(listed_under(page, 'targets').map(name_of)).toEqual(['Amamake - Fort'])

    as(PILOT)
    expect((await render()).page.querySelectorAll('input[value="targets"]').length).toBe(0)
})

test('removing a target asks first', async () => {
    as(FC)
    const { html } = await render()
    expect(html).not.toMatch(/hx-vals="[^"]*untarget/)
    expect(html).toMatch(/name="action" value="untarget"/)
    expect(html).toContain('Remove the target on Amamake - Fort?')
})

test('the reinforced filter also lists what a scout saw reinforced', async () => {
    rows = [PLAIN, structure({ id: 4, name: 'Seen - Reinforced', condition: 'reinforced' })]
    const { page } = await render()
    expect(listed_under(page, 'reinforced').map(name_of)).toEqual(['Seen - Reinforced'])
    expect(page.querySelector('input[value="reinforced"]')!.closest('label')!.textContent).toContain('1')
})

test('marking a target sends the note, and removing it clears it', async () => {
    as(FC)
    await render({ structure_id: '2', action: 'target', note: 'Soft' })
    await render({ structure_id: '1', action: 'untarget' })
    expect(calls).toEqual([
        { method: 'PUT', path: '/api/universe/structures/2/target', body: { is_target: true, note: 'Soft' } },
        { method: 'PUT', path: '/api/universe/structures/1/target', body: { is_target: false, note: '' } },
    ])
})

test('recording a condition sends it, and nothing unusual clears it', async () => {
    await render({ structure_id: '2', action: 'condition', condition: 'abandoned' })
    await render({ structure_id: '3', action: 'condition', condition: '' })
    expect(calls).toEqual([
        { method: 'PUT', path: '/api/universe/structures/2/condition', body: { condition: 'abandoned' } },
        { method: 'PUT', path: '/api/universe/structures/3/condition', body: { condition: '' } },
    ])
})

test('a refusal is a red toast, with the structure still open', async () => {
    refusal = 'You cannot record a condition'
    const { page, response } = await render({ structure_id: '2', action: 'condition', condition: 'abandoned' })
    expect(JSON.parse(response.headers.get('HX-Trigger')!)['toast:show']).toMatchObject({ tone: 'failed' })
    expect(row(page, 'Huola - Plain').classList.contains('is-open')).toBe(true)
})

test('the partial refuses an action the pilot has no gate for', async () => {
    expect((await render({ structure_id: '2', action: 'target', note: '' })).response.status).toBe(403)
    expect((await render({ structure_id: '1', action: 'untarget' })).response.status).toBe(403)
    as(PILOT)
    expect((await render({ structure_id: '2', action: 'condition', condition: '' })).response.status).toBe(403)
    expect(calls).toEqual([])
})

test('a bad structure id, action or condition gets 400 and reaches no API', async () => {
    as(FC)
    for (const form of [
        { structure_id: '12abc', action: 'confirm' },
        { structure_id: '0', action: 'target' },
        { action: 'untarget' },
        { structure_id: '2', action: 'delete' },
        { structure_id: '2', action: 'condition', condition: 'destroyed' },
        { structure_id: '2', action: 'condition' },
    ] as Record<string, string>[])
        expect((await render(form)).response.status).toBe(400)
    expect(calls).toEqual([])
})

test('a reported structure has a negative id, and every action takes it', async () => {
    as(FC)
    const structure_id = '-1000000000000000'
    for (const action of ['confirm', 'untarget'])
        expect((await render({ structure_id, action })).response.status).toBe(200)
    expect(calls.map((call) => call.path)).toEqual([
        '/api/universe/structures/-1000000000000000/confirm',
        '/api/universe/structures/-1000000000000000/target',
    ])
})
