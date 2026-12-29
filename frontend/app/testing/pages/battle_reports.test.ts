// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the pages read auth_token from it.)
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { Window } from 'happy-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const api = vi.hoisted(() => ({
    get_battle_report: vi.fn(),
    get_battle_reports: vi.fn(),
    patch_battle_report: vi.fn(),
    rebuild_battle_report: vi.fn(),
    delete_battle_report: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/brs', () => api)

import ListPage from '@/pages/brs/index.astro'
import ReportPage from '@/pages/brs/[slug].astro'
import ReportPartial from '@/pages/partials/brs_report_component.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'pilot', is_superuser: true }).encode()}`

const item = (slug: string, title: string) => ({
    slug, title, systems: [{ name: 'Amamake' }], status: 'ready', visibility: 'public', isk_destroyed: 2.4e9,
    started_at: '2026-12-20T18:00:00Z', created_by_name: 'Test Pilot',
})
const report = (changes: object = {}) => ({
    ...item('abc', 'Rifters on the Amamake gate'),
    start: '2026-12-20T18:00:00Z', end: '2026-12-20T18:30:00Z', minutes: 30, pilots: 12, description: '',
    can_manage: true, incomplete: false, error: '', killmails: [], sides: [], fights: [],
    brtools_url: 'https://br.evetools.org/br/1', zkill_url: 'https://zkillboard.com/related/1/',
    ...changes,
})

beforeEach(() => {
    for (const level of ['log', 'warn', 'error'] as const) vi.spyOn(console, level).mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => String(input).includes('/api/users/me/gates')
        ? new Response(JSON.stringify({ features: ['fleets.view'], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] }))
        : new Response('{}', { status: 404 })))
})
afterEach(() => {
    vi.unstubAllGlobals()
    vi.clearAllMocks()
})

async function render(component: any, path: string, { signed_in = true, ...options }: any = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(component, {
        request: new Request(`http://localhost${path}`, { method: options.method, headers: signed_in ? { cookie: AUTH } : {} }),
        params: options.params,
    })
    return { response, doc: new (new Window().DOMParser)().parseFromString(await response.text(), 'text/html') }
}
const texts = (doc: any, selector: string) => [...doc.querySelectorAll(selector)].map((node: any) => node.textContent.trim())

test('the list shows yours first, then everyone else\'s, each report once', async () => {
    api.get_battle_reports.mockImplementation(async (_token: string, mine: boolean) =>
        mine ? [item('mine', 'Huola gate camp')] : [item('other', 'Siseide roam'), item('mine', 'Huola gate camp')])
    const { doc } = await render(ListPage, '/brs/')

    expect(texts(doc, 'main h1')).toEqual(['Fleets'])
    expect(texts(doc, '.brs-list__heading')).toEqual(['Yours', "Everyone else's"])
    expect(texts(doc, '.brs-list__title')).toEqual(['Huola gate camp', 'Siseide roam'])
})

test('without reports of your own the list has no headings', async () => {
    api.get_battle_reports.mockImplementation(async () => [item('other', 'Siseide roam')])
    const { doc } = await render(ListPage, '/brs/', { signed_in: false })

    expect(api.get_battle_reports).toHaveBeenCalledTimes(1)
    expect(texts(doc, '.brs-list__heading')).toEqual([])
    expect(texts(doc, '.brs-list__title')).toEqual(['Siseide roam'])
})

test('a report is titled by its name, with its tools at the foot', async () => {
    api.get_battle_report.mockResolvedValue(report())
    const { doc } = await render(ReportPage, '/brs/abc/', { params: { slug: 'abc' } })

    expect(texts(doc, 'main h1')).toEqual(['Rifters on the Amamake gate'])
    const foot = doc.querySelector('.page-foot')!.textContent!
    for (const tool of ['Rebuild', 'Delete', 'br.evetools', 'zKillboard']) expect(foot).toContain(tool)
    expect(doc.querySelector('.brs-report')!.textContent!.replace(foot, '')).not.toContain('Rebuild')
})

test('a new title reloads the page; the same title only redraws the report', async () => {
    const shown = '/partials/brs_report_component/?slug=abc&shown=Rifters%20on%20the%20Amamake%20gate'
    api.get_battle_report.mockResolvedValue(report())
    const same = await render(ReportPartial, shown)
    expect(same.response.headers.get('HX-Refresh')).toBeNull()
    expect(same.doc.querySelector('#brs-report')).not.toBeNull()

    api.get_battle_report.mockResolvedValue(report({ title: 'Fortizar in Auga' }))
    const renamed = await render(ReportPartial, shown)
    expect(renamed.response.headers.get('HX-Refresh')).toBe('true')
})
