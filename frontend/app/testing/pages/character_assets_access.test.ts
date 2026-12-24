import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ assets: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => true,
}))
vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_assets: api.assets,
}))

import AssetsPage from '@/pages/character/assets.astro'

const open = async () => {
    const container = await AstroContainer.create()
    const request = new Request('https://my.minmatar.org/character/assets/?character_id=7')
    return container.renderToResponse(AssetsPage, { request })
}

beforeEach(() => api.assets.mockReset())

describe("another pilot's assets page", () => {
    test('is forbidden when the API refuses the viewer', async () => {
        api.assets.mockRejectedValueOnce(Object.assign(new Error('no'), { cause: 403 }))
        expect((await open()).status).toBe(403)
    })
})
