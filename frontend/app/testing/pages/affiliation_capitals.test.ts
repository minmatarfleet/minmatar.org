import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'
import { tracked } from '../../rust/fixtures/features/capitals'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, allowed: true }))
const api = vi.hoisted(() => ({ get: vi.fn(), track: vi.fn(), stop: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => viewer.allowed,
}))
vi.mock('@helpers/api.minmatar.org/capital_intel', () => ({
    get_capital_pilots: api.get,
    add_capital_target: api.track,
    remove_capital_target: api.stop,
}))

import Partial from '@/pages/partials/affiliation_capitals_component.astro'
import { capitals_tab_url, hull_counts } from '@helpers/capital_intel'

const refused = (status: number, message = '') => Object.assign(new Error(message), { cause: status })

async function render(query: string, method = 'GET') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Partial, {
        partial: true,
        request: new Request(`https://example.test/partials/affiliation_capitals_component/?${query}`, { method }),
    })
    const toast = JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
    return { status: response.status, html: await response.text(), toast }
}

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.allowed = true
    Object.values(api).forEach((mock) => mock.mockReset())
    api.get.mockResolvedValue(tracked)
})

test('the first 15 active pilots show, the rest wait behind a button', async () => {
    const { html } = await render('alliance_id=110')
    const rows: string[] = html.match(/<tr[^>]*data-view="active"[^>]*>/g) ?? []
    expect(rows).toHaveLength(18)
    expect(rows.filter((row) => !row.includes('display: none'))).toHaveLength(15)
    expect(html).toContain('Show all 18')
    expect(html).toContain('Hold the Fortizar')
})

test('a group nobody tracks has one button, which tracks it', async () => {
    api.get.mockRejectedValueOnce(refused(404))
    const { html } = await render('alliance_id=110')
    expect(html).toContain('Track their capitals')
    expect(html).not.toContain('<table')

    const now_tracked = await render('alliance_id=110&action=track', 'POST')
    expect(now_tracked.html).toContain('Show all 18')
    expect(now_tracked.toast).toEqual({ text: 'Tracking their capitals' })
    expect(api.track).toHaveBeenCalledWith('token', { alliance_id: 110 })
    expect((await render('alliance_id=110&action=stop', 'POST')).toast).toEqual({ text: 'Stopped tracking their capitals' })
    expect(api.stop).toHaveBeenCalledWith('token', 110)
})

test('a refused change is a red toast with why, an unknown one is not sent', async () => {
    api.track.mockRejectedValue(refused(400, 'No alliance by that name.'))
    expect((await render('alliance_id=110&action=track', 'POST')).toast).toEqual({ text: 'Nothing was changed. No alliance by that name.', tone: 'failed' })
    expect((await render('alliance_id=110&action=forget', 'POST')).status).toBe(400)
    expect((await render('', 'GET')).status).toBe(404)
})

test('only Fleet Commanders and Recon get it', async () => {
    expect(capitals_tab_url((path) => path, {} as any, 'alliance', 110)).toContain('alliance_id=110')
    expect(capitals_tab_url((path) => path, {} as any, 'corporation', 110)).toBe('')
    viewer.allowed = false
    expect(capitals_tab_url((path) => path, {} as any, 'alliance', 110)).toBe('')
    expect((await render('alliance_id=110')).status).toBe(403)
    expect(api.get).not.toHaveBeenCalled()
})

test('a pilot who flies two classes counts in both', () => {
    expect(hull_counts([{ hulls: [485, 547] }, { hulls: [485] }]).filter(({ count }) => count > 0))
        .toEqual([{ group_id: 485, count: 2 }, { group_id: 547, count: 1 }])
})
