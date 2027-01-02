// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import {
    break_up_coalition,
    change_coalition,
    change_record,
    find_groups,
    decide_recommendation,
    get_agreements,
    get_coalition_options,
    get_standing_group,
    get_standings,
    leave_coalition,
    make_coalition,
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

test('each coalition call asks its endpoint as the viewer', async () => {
    const league = { name: 'The League', standing: 'frenemy' as const, alliance_ids: [1, 2] }
    client.api_request.mockResolvedValue({ results: [], agreements: [], id: 9 })
    await get_agreements('token')
    await find_groups('token', 'glass', 'alliance')
    await get_coalition_options('token', [1, 2])
    expect(await make_coalition('token', league)).toMatchObject({ id: 9 })
    await change_coalition('token', 9, { ...league, was_alliance_ids: [1] })
    await leave_coalition('token', 9, 2)
    await break_up_coalition('token', 9)

    const calls = client.api_request.mock.calls.map(([url, options]) => [url.split('/api/intel/standings')[1], options.method ?? 'GET', options.body])
    expect(calls).toEqual([
        ['/agreements', 'GET', undefined],
        ['/search?q=glass&kind=alliance', 'GET', undefined],
        ['/coalitions/options?ids=1%2C2', 'GET', undefined],
        ['/coalitions', 'POST', league],
        ['/coalitions/9', 'PATCH', { ...league, was_alliance_ids: [1] }],
        ['/coalitions/9/leave', 'POST', { alliance_id: 2 }],
        ['/coalitions/9', 'DELETE', undefined],
    ])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})
