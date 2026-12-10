// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_reactions } from '@helpers/api.minmatar.org/reactions'

beforeEach(() => {
    client.api_request.mockReset()
    client.api_request.mockResolvedValue({ refineries: [] })
})

test('without a refinery it asks for the sell mode only', async () => {
    await get_reactions()

    const url: string = client.api_request.mock.calls[0][0]
    expect(url).toContain('/api/industry/reactions?')
    expect(url).toContain('mode=sell')
    expect(url).not.toContain('refinery=')
})

test('a chosen refinery and instant mode go in the query', async () => {
    await get_reactions(1049588174021, 'instant')

    const url: string = client.api_request.mock.calls[0][0]
    expect(url).toContain('refinery=1049588174021')
    expect(url).toContain('mode=instant')
})
