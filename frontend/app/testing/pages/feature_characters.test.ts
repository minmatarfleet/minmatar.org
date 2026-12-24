// The shared "Who can see it" list: its partial saves each change at once, and only superusers get it on Ship orders.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { nine_characters } from '../../rust/fixtures/features/feature-characters'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } }))
const request = vi.hoisted(() => vi.fn())
const cleared = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ clear_gates_cache: cleared }))
vi.mock('@helpers/api.minmatar.org/client', () => ({ api_request: request }))

import Partial from '@/pages/partials/feature_characters_component.astro'

const API = '/api/features/freight.ships/characters'

async function list(form?: Record<string, string>, code = 'freight.ships') {
    const container = await AstroContainer.create()
    const url = `https://my.minmatar.org/partials/feature_characters_component/?code=${code}`
    return container.renderToResponse(Partial, {
        request: new Request(url, form ? { method: 'POST', body: new URLSearchParams(form) } : {}),
    })
}

const last_call = () => {
    const [url, options] = request.mock.calls[0]
    return [options.method ?? 'GET', String(url).replace(/^.*\/api\//, '/api/'), options.body]
}

beforeEach(() => {
    viewer.auth_token = 'token'
    request.mockReset()
    cleared.mockReset()
})

describe('who can see a feature in testing', () => {
    test('lists the added characters and searches the way campaigns do', async () => {
        request.mockResolvedValue(nine_characters)
        const html = await (await list()).text()
        expect(last_call()).toEqual(['GET', API, undefined])
        expect(html).toContain('Who can see Ships')
        expect(html).toContain('Remove Arna Kvist')
        expect(html).toContain('/partials/campaign_character_search_component')
        expect(html).not.toContain('nobody can supply their own order')
        expect(cleared).not.toHaveBeenCalled()
    })

    test('Ship orders says it takes two pilots', async () => {
        request.mockResolvedValue([])
        const html = await (await list(undefined, 'market.ship_orders')).text()
        expect(html).toContain('Who can see Ship orders')
        expect(html).toContain('nobody can supply their own order')
    })

    test.each([
        [{ action: 'add', character_name: 'Arna Kvist' }, ['POST', API, { character_name: 'Arna Kvist' }]],
        [{ action: 'remove', character_id: '7' }, ['DELETE', `${API}/7`, undefined]],
    ])('saves %o at once and drops the cached gates', async (form, sent) => {
        request.mockResolvedValue(nine_characters)
        expect((await list(form)).status).toBe(200)
        expect(last_call()).toEqual(sent)
        expect(request).toHaveBeenCalledTimes(1)
        expect(cleared).toHaveBeenCalledTimes(1)
    })

    test('a name nobody has says so and keeps the list', async () => {
        request.mockRejectedValueOnce(new Error('No character is called Arna Kvis.')).mockResolvedValue(nine_characters)
        const html = await (await list({ action: 'add', character_name: 'Arna Kvis' })).text()
        expect(html).toContain('No character is called Arna Kvis.')
        expect(html).toContain('Remove Arna Kvist')
    })

    test('nobody else gets the list', async () => {
        request.mockRejectedValue(Object.assign(new Error('feature_denied'), { cause: 403 }))
        expect(await (await list()).text()).not.toContain('feature-characters__panel')
        expect((await list(undefined, 'constructor')).status).toBe(404)
        viewer.auth_token = false
        expect((await list()).status).toBe(403)
    })
})
