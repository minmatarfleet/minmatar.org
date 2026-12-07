// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// The results page puts a rating's options in the order the survey asks them,
// on one red to green scale, and keeps internal question keys off the page (#3409).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

const get_report = vi.fn()
vi.mock('@helpers/api.minmatar.org/surveys', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/surveys')>()),
    get_report: (...args: unknown[]) => get_report(...args),
    get_corp_report: async () => ({ corps: [], min_n: 3 }),
}))

import Page from '@/pages/surveys/[id]/results.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'lead' }).encode()}`

// Votes arrived in the order 4, 5, N/A, 3, 2 and nobody voted 1.
const teams = {
    key: 'ops.teams', label: 'How are our tribes doing?', type: 'matrix', group: '', scale_labels: null,
    n: 5, mean: null, rows: { capitals: 'Capitals' },
    options: ['1', '2', '3', '4', '5', 'N/A'], scale_kind: 'rating',
    distribution: { 'capitals|4': 3, 'capitals|5': 2, 'capitals|N/A': 1, 'capitals|3': 1, 'capitals|2': 1 },
}

const report = {
    campaign_id: 1, title: '2026 Q4', response_count: 5,
    sections: [{ key: 'ops', title: 'Tribes', questions: [teams] }],
    write_ins: [{ key: 'ops.teams_why', label: 'Why?', responses: [] }],
}

const RESULTS_FEATURE = {
    features: ['surveys.results.view'], legacy: { permissions: [] }, gate_source: 'features', led_corporations: [],
}
let gates_response: object = RESULTS_FEATURE

beforeEach(() => {
    gates_response = RESULTS_FEATURE
    get_report.mockReset()
    get_report.mockResolvedValue(report)
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname

        if (path === '/api/users/me/gates')
            return new Response(JSON.stringify(gates_response))
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { id: '1' },
        request: new Request('http://localhost/surveys/1/results/', { headers: { cookie: AUTH } }),
    })
    return response.text()
}

const bar_labels = (html: string) => [...html.matchAll(/class="[^"]*bar__lbl[^"]*"[^>]*>([^<]*)</g)].map((m) => m[1])
const bar_colors = (html: string) => [...html.matchAll(/class="[^"]*bar__fill[^"]*"[^>]*style="[^"]*background:([^"]*)"/g)].map((m) => m[1])

test('a matrix lists its options 1 to 5, then N/A, with the unvoted ones too', async () => {
    expect(bar_labels(await render())).toEqual(['1', '2', '3', '4', '5', 'N/A'])
})

test('a matrix runs red at 1 to green at 5, with N/A faded', async () => {
    const colors = bar_colors(await render())

    expect(colors[0]).toContain('var(--fleet-red)')
    expect(colors[0]).not.toContain('var(--green)')
    expect(colors[4]).toBe('color-mix(in srgb, var(--green) 100%, var(--fleet-yellow))')
    expect(colors[5]).toBe('var(--faded)')
})

test('internal question keys are not shown', async () => {
    const html = await render()

    expect(html).toContain('How are our tribes doing?')
    expect(html).not.toMatch(/>\s*ops\.teams(_why)?\s*</)
})

// Owner decision 2026-12-07: whoever manages surveys can read their results.
test('a survey manager opens the results page while the site runs on legacy gates', async () => {
    gates_response = {
        features: [], legacy: { permissions: ['surveys.change_surveycampaign'] }, gate_source: 'legacy', led_corporations: [],
    }

    expect(await render()).toContain('How are our tribes doing?')
})

test('a pilot without survey management still gets no results page', async () => {
    gates_response = {
        features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [],
    }

    expect(await render()).not.toContain('How are our tribes doing?')
})
