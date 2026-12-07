// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// A survey card on /surveys/ has one action menu: "View results" first (only
// for people who can view results), then Edit survey, with no separate gear
// link beside it (#3424).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

vi.mock('@helpers/api.minmatar.org/surveys', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/surveys')>()),
    get_active_survey: async () => ({ campaign: null, has_responded: false }),
    get_changelog: async () => [],
    list_campaigns: async () => [CLOSED],
    get_corp_progress: async () => ({ corps: [] }),
}))

import Page from '@/pages/surveys/index.astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 5, username: 'leader' }).encode()}`

const CLOSED = {
    id: 7, year: 2026, quarter: 3, title: '2026 Q3 Community Survey', status: 'closed',
    response_count: 140, definition_key: 'community',
}

let features: string[] = []

beforeEach(() => {
    features = []
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/users/me/gates')
            return json({ features, legacy: { permissions: [] }, gate_source: 'features', led_corporations: [] })
        return json({}, 404)
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render() {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost/surveys/', { headers: { cookie: AUTH } }),
    })
    return response.text()
}

const menu = (html: string) => {
    const start = html.indexOf('action-menu__list')
    return html.slice(start, html.indexOf('</nav>', start))
}

test('a closed survey card lists View results first and Edit survey in the same menu', async () => {
    features = ['surveys.manage', 'surveys.results.view']

    const html = await render()
    const items = menu(html)

    expect(items).toContain('/surveys/7/results')
    expect(items).toContain('/surveys/7/edit')
    expect(items.indexOf('View results')).toBeLessThan(items.indexOf('Edit survey'))
    expect(items.indexOf('Edit survey')).toBeLessThan(items.indexOf('Copy share link'))
})

test('a survey card has no gear link beside the action menu', async () => {
    features = ['surveys.manage', 'surveys.results.view']

    const html = await render()

    expect(html).not.toContain('icon-btn')
    expect(html).not.toContain('⚙')
    expect(html.match(/\/surveys\/7\/edit/g)).toHaveLength(1)
})

test('the card menu leaves out View results without the results gate', async () => {
    features = ['surveys.manage']

    const html = await render()
    const items = menu(html)

    expect(items).toContain('Edit survey')
    expect(items).not.toContain('View results')
    expect(html).not.toContain('/surveys/7/results')
})
