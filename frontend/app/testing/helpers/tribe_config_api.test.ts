// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(), api_response: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_response: client.api_response,
}))

import * as tribes from '@helpers/api.minmatar.org/tribes'

const route = (url: string) => url.slice(url.indexOf('/api/'))
const answer = (status: number, body?: unknown) =>
    new Response(body === undefined ? null : JSON.stringify(body), { status })

/** The one api_response call: [method, path, token, body]. */
const sent = () => client.api_response.mock.calls.map(([url, options]) => [
    options.method, route(url), options.token, options.body,
])

beforeEach(() => {
    client.api_request.mockReset()
    client.api_response.mockReset()
    client.api_request.mockResolvedValue({})
})

describe('chief tools', () => {
    test('a withdrawn offer posts to the volunteer', async () => {
        await tribes.withdraw_chief_volunteer('tok', 5)
        expect(client.api_request.mock.calls[0][1]).toMatchObject({ method: 'POST', token: 'tok' })
        expect(route(client.api_request.mock.calls[0][0])).toBe('/api/tribes/chief-volunteers/5/withdraw')
    })

    test('candidate search is scoped to a group, else a tribe, else everyone', async () => {
        await tribes.get_chief_candidates('tok', 'bob', 4)
        await tribes.get_chief_candidates('tok', 'bob', null, 2)
        await tribes.get_chief_candidates('tok', 'bob')

        expect(client.api_request.mock.calls.map(([url]) => route(url))).toEqual([
            '/api/tribes/chief-candidates?q=bob&tribe_group_id=4',
            '/api/tribes/chief-candidates?q=bob&tribe_id=2',
            '/api/tribes/chief-candidates?q=bob',
        ])
    })

    test('a tribe has one chief; a group swaps, adds or removes one of its chiefs', async () => {
        await tribes.set_chief('tok', 2, null, 9)
        await tribes.set_chief('tok', 2, 4, null, 7)

        const [tribe_seat, group_seat] = client.api_request.mock.calls
        expect(route(tribe_seat[0])).toBe('/api/tribes/2/chief')
        expect(tribe_seat[1]).toMatchObject({ method: 'PUT', token: 'tok', body: { user_id: 9 } })
        expect(route(group_seat[0])).toBe('/api/tribes/2/groups/4/chief')
        expect(group_seat[1].body).toEqual({ user_id: null, replaces_user_id: 7 })
    })

    test('the target goes to the group', async () => {
        await tribes.set_chief_target('tok', 2, 4, 3)
        const [call] = client.api_request.mock.calls
        expect(route(call[0])).toBe('/api/tribes/2/groups/4/chief-target')
        expect(call[1]).toMatchObject({ method: 'PUT', token: 'tok', body: { chief_target: 3 } })
    })

    test('stepping down names a successor only when given', async () => {
        client.api_response.mockImplementation(async () => answer(200, { ok: true }))

        await tribes.step_down_chief('tok', 2, null, null)
        await tribes.step_down_chief('tok', 2, 4, 7)

        expect(sent()).toEqual([
            ['POST', '/api/tribes/2/chief/step-down', 'tok', {}],
            ['POST', '/api/tribes/2/groups/4/chief/step-down', 'tok', { successor_user_id: 7 }],
        ])
    })
})

describe('corporation follows', () => {
    test('managers read the group’s follows', async () => {
        await tribes.get_group_corporation_follows('tok', 4)
        expect(route(client.api_request.mock.calls[0][0])).toBe('/api/tribes/groups/4/corporation-follows')
        expect(client.api_request.mock.calls[0][1].token).toBe('tok')
    })

    test('a decision returns the refreshed follows', async () => {
        client.api_response.mockResolvedValue(answer(200, [{ id: 3 }]))

        const result = await tribes.decide_group_corporation_follow('tok', 4, 3, { approve: true } as any)

        expect(result).toEqual([{ id: 3 }])
        expect(sent()).toEqual([['POST', '/api/tribes/groups/4/corporation-follows/3', 'tok', { approve: true }]])
    })

    test('a refusal throws the API’s reason, or the status when it gave none', async () => {
        client.api_response.mockResolvedValueOnce(answer(403, { detail: 'Not your group.' }))
        await expect(tribes.decide_group_corporation_follow('tok', 4, 3, {} as any))
            .rejects.toThrow(tribes.GroupFollowError)

        client.api_response.mockResolvedValueOnce(answer(404, { detail: 'Gone.' }))
        await expect(tribes.decide_group_corporation_follow('tok', 4, 3, {} as any)).rejects.toThrow('Gone.')

        client.api_response.mockResolvedValueOnce(answer(404))
        await expect(tribes.decide_group_corporation_follow('tok', 4, 3, {} as any)).rejects.toThrow('HTTP 404')
    })
})

describe('superuser configuration', () => {
    test('reads answer null for a refusal instead of throwing', async () => {
        await tribes.get_group_config('tok', 4)
        await tribes.get_config_log('tok')

        const [config, log] = client.api_request.mock.calls
        expect([route(config[0]), config[1].allow]).toEqual(['/api/tribes/groups/4/config', [403, 404]])
        expect([route(log[0]), log[1].allow]).toEqual(['/api/tribes/config-log?', [403]])
    })

    test('the log drops filters that are undefined', async () => {
        await tribes.get_config_log('tok', { tribe_id: 2, group_id: undefined, limit: 25, offset: 0 })
        expect(route(client.api_request.mock.calls[0][0])).toBe('/api/tribes/config-log?tribe_id=2&limit=25&offset=0')
    })

    test('writes use their method, path and body', async () => {
        client.api_response.mockImplementation(async () => answer(200, {}))

        await tribes.update_group_rules('tok', 4, { fleets_enabled: true } as any)
        await tribes.set_group_grant('tok', 4, 'fleets.run', true)
        await tribes.set_group_lock('tok', 4, 'ranks', 6, false)
        await tribes.update_tribe_settings('tok', 2, { name: 'x' } as any)
        await tribes.update_group_about('tok', 4, { description: 'd', content: 'c' })

        expect(sent()).toEqual([
            ['PATCH', '/api/tribes/groups/4/rules', 'tok', { fleets_enabled: true }],
            ['PUT', '/api/tribes/groups/4/grants', 'tok', { code: 'fleets.run', granted: true }],
            ['PUT', '/api/tribes/groups/4/ranks/6/lock', 'tok', { locked: false }],
            ['PATCH', '/api/tribes/2/settings', 'tok', { name: 'x' }],
            ['PATCH', '/api/tribes/groups/4/about', 'tok', { description: 'd', content: 'c' }],
        ])
    })

    test('a refused write throws TribeStructureError with the reason or the status', async () => {
        client.api_response.mockResolvedValueOnce(answer(409, { detail: 'Locked by a superuser.' }))
        await expect(tribes.set_group_lock('tok', 4, 'requirements', 1, true))
            .rejects.toThrow(tribes.TribeStructureError)

        client.api_response.mockResolvedValueOnce(answer(502, { detail: 'Discord is down.' }))
        await expect(tribes.update_group_rules('tok', 4, {} as any)).rejects.toThrow('Discord is down.')

        client.api_response.mockResolvedValueOnce(answer(400))
        await expect(tribes.update_group_about('tok', 4, {} as any)).rejects.toThrow('Error 400')
    })
})
