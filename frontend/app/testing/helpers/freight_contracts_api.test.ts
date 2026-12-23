// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(async () => []) }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_contracts, get_contracts_history } from '@helpers/api.minmatar.org/freights'

const asked = () => client.api_request.mock.calls[0] as unknown as [string, { token: string }]

beforeEach(() => client.api_request.mockClear())

test('the queue is asked for as the viewer', async () => {
    await get_contracts('token')
    expect(asked()[0].endsWith('/api/freight/contracts')).toBe(true)
    expect(asked()[1].token).toBe('token')
})

test('history asks for one page, with the search escaped', async () => {
    await get_contracts_history({ q: 'auga & co', limit: 50, offset: 100 }, 'token')
    expect(asked()[0].endsWith('/api/freight/contracts/history?limit=50&offset=100&q=auga+%26+co')).toBe(true)
    expect(asked()[1].token).toBe('token')
})

test('history without a search leaves it out', async () => {
    await get_contracts_history({ q: '', limit: 50, offset: 0 })
    expect(asked()[0]).not.toContain('q=')
})
