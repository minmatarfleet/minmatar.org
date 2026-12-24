// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', () => client)

import { get_all_assets, get_idle_assets, set_assets_private } from '@helpers/api.minmatar.org/idle_assets'

test('each call goes to the pilot’s own assets with their token', async () => {
    await get_idle_assets('token')
    await get_all_assets('token')
    await set_assets_private('token', true)

    expect(client.api_request.mock.calls.map(([url, options]) => [url.split('/api/idle-assets')[1], options])).toEqual([
        ['/mine', { token: 'token' }],
        ['/mine/everything', { token: 'token' }],
        ['/privacy', { method: 'PUT', token: 'token', body: { private: true } }],
    ])
})
