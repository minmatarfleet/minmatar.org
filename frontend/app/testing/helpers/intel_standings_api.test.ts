// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import {
    change_record,
    find_groups,
    decide_recommendation,
    get_standing_group,
    get_standings,
    read_kill_history,
    remove_record,
    remove_standing,
    save_record,
    set_standing,
    start_from_campaign,
    undo_recommendation,
} from '@helpers/api.minmatar.org/intel_standings'

beforeEach(() => client.api_request.mockReset().mockResolvedValue({ results: [] }))

test('each standings call asks its endpoint as the viewer', async () => {
    const note = { audience: 'alliance' as const, text: 'Hello' }
    await get_standings('token')
    await find_groups('token', 'glass & lantern')
    await get_standing_group('token', 'alliance', 99000924)
    await start_from_campaign('token', 4)
    await set_standing('token', 'alliance', 99000924, { standing: 'enemy' })
    await remove_standing('token', 'alliance', 99000924)
    await read_kill_history('token', 'alliance', 99000924)
    await save_record('token', 'alliance', 99000924, { kind: 'note', ...note })
    await change_record('token', 7, note)
    await remove_record('token', 7)
    await decide_recommendation('token', 'alliance', 99000924, { key: 'drill:1', verdict: 'confirmed' })
    await undo_recommendation('token', 3)

    const calls = client.api_request.mock.calls.map(([url, options]) => [url.split('/api/intel/standings')[1], options.method ?? 'GET', options.body])
    expect(calls).toEqual([
        ['', 'GET', undefined],
        ['/search?q=glass+%26+lantern', 'GET', undefined],
        ['/alliance/99000924', 'GET', undefined],
        ['/campaign', 'POST', { campaign_id: 4 }],
        ['/alliance/99000924', 'PUT', { standing: 'enemy' }],
        ['/alliance/99000924', 'DELETE', undefined],
        ['/alliance/99000924/read', 'POST', undefined],
        ['/alliance/99000924/records', 'POST', { kind: 'note', ...note }],
        ['/records/7', 'PATCH', note],
        ['/records/7', 'DELETE', undefined],
        ['/alliance/99000924/recommendations', 'POST', { key: 'drill:1', verdict: 'confirmed' }],
        ['/recommendations/3', 'DELETE', undefined],
    ])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})
