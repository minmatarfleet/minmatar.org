// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(), api_response: vi.fn(), api_status_is: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_response: client.api_response,
    api_status_is: client.api_status_is,
}))

import {
    create_assistant_key,
    disconnect_assistant_app,
    get_assistant_calls,
    get_assistants,
    revoke_assistant_key,
} from '@helpers/api.minmatar.org/assistants'

const path = (url: string) => url.split('/api/assistants')[1]

beforeEach(() => {
    client.api_request.mockReset()
    client.api_response.mockReset()
    client.api_status_is.mockReset()
})

test('reads ask for the member’s own assistants and calls with their token', async () => {
    await get_assistants('token')
    await get_assistant_calls('token', 5)

    expect(client.api_request.mock.calls.map(([url]) => path(url))).toEqual(['', '/calls?limit=5'])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})

test('revoking and disconnecting delete one id', async () => {
    await revoke_assistant_key('token', 7)
    await disconnect_assistant_app('token', 9)

    expect(client.api_status_is.mock.calls.map(([url, options]) => [path(url), options.method])).toEqual([
        ['/keys/7', 'DELETE'],
        ['/apps/9', 'DELETE'],
    ])
})

test('a created key comes back once, a refusal comes back in words', async () => {
    client.api_response.mockResolvedValueOnce(new Response(JSON.stringify({ key: 'mfk_secret', name: 'Gem' }), { status: 201 }))
    const made = await create_assistant_key('token', 'Gem', 90)

    expect(made.created?.key).toBe('mfk_secret')
    expect(made.error).toBeNull()
    expect(JSON.parse(client.api_response.mock.calls[0][1].body ? JSON.stringify(client.api_response.mock.calls[0][1].body) : '{}')).toEqual({ name: 'Gem', expires_in_days: 90 })

    client.api_response.mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'You can have 5 active keys: revoke one first' }), { status: 400 }))
    const refused = await create_assistant_key('token', 'Six', null)

    expect(refused.created).toBeNull()
    expect(refused.error).toContain('5 active keys')
})
