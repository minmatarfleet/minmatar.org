// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(), api_status_is: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
    api_status_is: client.api_status_is,
}))

import {
    disconnect_assistant_app,
    get_assistant_calls,
    get_assistants,
} from '@helpers/api.minmatar.org/assistants'

const path = (url: string) => url.split('/api/assistants')[1]

beforeEach(() => {
    client.api_request.mockReset()
    client.api_status_is.mockReset()
})

test('reads ask for the member’s own assistants and calls with their token', async () => {
    await get_assistants('token')
    await get_assistant_calls('token', 5)

    expect(client.api_request.mock.calls.map(([url]) => path(url))).toEqual(['', '/calls?limit=5'])
    expect(client.api_request.mock.calls.every(([, options]) => options.token === 'token')).toBe(true)
})

test('disconnecting deletes one app id', async () => {
    await disconnect_assistant_app('token', 9)

    expect(client.api_status_is.mock.calls.map(([url, options]) => [path(url), options.method])).toEqual([
        ['/apps/9', 'DELETE'],
    ])
    expect(client.api_status_is.mock.calls[0][2]).toBe(204)
})
