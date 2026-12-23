// The shared "Who can see it" setting: its partial saves each change and its search lists who can be added.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { nine_pilots, nobody_added, whole_alliance } from '../../rust/fixtures/features/feature-audience'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } }))
const request = vi.hoisted(() => vi.fn())
const cleared = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ clear_gates_cache: cleared }))
vi.mock('@helpers/api.minmatar.org/client', () => ({ api_request: request }))

import SettingPartial from '@/pages/partials/feature_audience_component.astro'
import SearchPartial from '@/pages/partials/feature_audience_search_component.astro'

const SITE = 'https://my.minmatar.org'

async function call(component: any, path: string, form?: Record<string, string>) {
    const container = await AstroContainer.create()
    const body = new URLSearchParams(form)
    return container.renderToResponse(component, { request: new Request(`${SITE}${path}`, form ? { method: 'POST', body } : {}) })
}

const setting = (form?: Record<string, string>) => call(SettingPartial, '/partials/feature_audience_component/?code=freight.ships', form)
const last_call = () => {
    const [url, options] = request.mock.calls[0]
    return [options.method ?? 'GET', String(url).replace(/^.*\/api\//, '/api/'), options.body]
}

beforeEach(() => {
    viewer.auth_token = 'token'
    request.mockReset()
    cleared.mockReset()
})

describe('who can see a feature', () => {
    test('shows the added pilots under the feature\'s name', async () => {
        request.mockResolvedValue(nine_pilots)
        const html = await (await setting()).text()
        expect(last_call()).toEqual(['GET', '/api/features/freight.ships/audience', undefined])
        expect(html).toContain('Who can see Ships')
        expect(html).toContain('Remove Arna Kvist')
        expect(cleared).not.toHaveBeenCalled()
    })

    test.each([
        [{ action: 'audience', audience: 'alliance' }, ['PATCH', '/api/features/freight.ships/audience', { audience: 'alliance' }], whole_alliance],
        [{ action: 'audience', audience: 'added' }, ['PATCH', '/api/features/freight.ships/audience', { audience: 'added' }], nobody_added],
        [{ action: 'add', user_id: '7' }, ['POST', '/api/features/freight.ships/audience/pilots', { user_id: 7 }], nine_pilots],
        [{ action: 'remove', user_id: '7' }, ['DELETE', '/api/features/freight.ships/audience/pilots/7', undefined], nobody_added],
    ])('saves %o at once and drops the cached gates', async (form, sent, answer) => {
        request.mockResolvedValue(answer)
        const response = await setting(form)
        expect(response.status).toBe(200)
        expect(last_call()).toEqual(sent)
        expect(request).toHaveBeenCalledTimes(1)
        expect(cleared).toHaveBeenCalledTimes(1)
    })

    test('a refused change says why and shows the setting as it is', async () => {
        request.mockRejectedValueOnce(new Error('Only alliance pilots can be added.')).mockResolvedValue(nine_pilots)
        const html = await (await setting({ action: 'add', user_id: '7' })).text()
        expect(html).toContain('Only alliance pilots can be added.')
        expect(html).toContain('Remove Arna Kvist')
    })

    test('a pilot who doesn\'t manage the feature sees no setting', async () => {
        request.mockRejectedValue(Object.assign(new Error('feature_denied'), { cause: 403 }))
        const html = await (await setting()).text()
        expect(html).not.toContain('feature-audience__panel')
    })

    test('signed out is refused', async () => {
        viewer.auth_token = false
        expect((await setting()).status).toBe(403)
        expect((await call(SearchPartial, '/partials/feature_audience_search_component/?code=freight.ships&q=ha')).status).toBe(403)
    })

    test('the search lists pilots to add, or says there are none', async () => {
        const search = (q: string) => call(SearchPartial, `/partials/feature_audience_search_component/?code=freight.ships&q=${q}`)
        request.mockResolvedValue([{ user_id: 7, character_id: 90000005, character_name: 'Halla Brekk' }])
        const html = await (await search('ha')).text()
        expect(last_call()[1]).toBe('/api/features/freight.ships/audience/candidates?q=ha')
        expect(html).toMatch(/role="option"[^>]*data-value="7"[^>]*data-label="Halla Brekk"/)
        request.mockRejectedValue(new Error('down'))
        expect(await (await search('ha')).text()).toContain('No matches.')
        request.mockClear()
        await search('h')
        expect(request).not.toHaveBeenCalled()
    })
})
