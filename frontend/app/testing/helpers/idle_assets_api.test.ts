// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', () => client)

import {
    add_asset_organizer,
    answer_asset_ask,
    ask_for_assets,
    get_asset_organizers,
    get_assets_access,
    get_idle_assets,
    remove_asset_organizer,
    set_assets_private,
} from '@helpers/api.minmatar.org/idle_assets'

beforeEach(() => client.api_request.mockReset())

test('each call goes to the pilot’s own assets with their token', async () => {
    await get_idle_assets('token')
    await set_assets_private('token', true)

    expect(client.api_request.mock.calls.map(([url, options]) => [url.split('/api/idle-assets')[1], options])).toEqual([
        ['/mine', { token: 'token' }],
        ['/privacy', { method: 'PUT', token: 'token', body: { private: true } }],
    ])
})

test('asks, answers and organizers send what was picked', async () => {
    const ask = { kind: 'ship' as const, pilots: [{ user_id: 1, type_id: 2, location_id: 3 }], to_location_id: 4, note: '' }
    await get_assets_access('token')
    await ask_for_assets('token', 'alliance', ask)
    await answer_asset_ask('token', 9, 'moving')
    await get_asset_organizers('token')
    await add_asset_organizer('token', 'Mira Tash')
    await remove_asset_organizer('token', 5)
    expect(client.api_request.mock.calls.map(([url, options]) => [url.split('/api/idle-assets')[1], options.method, options.body])).toEqual([
        ['/access', undefined, undefined],
        ['/alliance/asks', 'POST', ask],
        ['/asks/9/answer', 'POST', { answer: 'moving' }],
        ['/organizers', undefined, undefined],
        ['/organizers', 'POST', { pilot_name: 'Mira Tash' }],
        ['/organizers/5', 'DELETE', undefined],
    ])
})
