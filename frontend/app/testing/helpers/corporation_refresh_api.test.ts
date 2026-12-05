// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
}))

import { get_corporation_refresh, refresh_corporation } from '@helpers/api.minmatar.org/corporations'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

test('reads when ESI last read the corporation', async () => {
    client.api_response.mockResolvedValue(json({ esi_refreshed_at: '2026-12-01T10:00:00Z' }))
    const data = await get_corporation_refresh('token', 98000001)
    expect(data.esi_refreshed_at).toBe('2026-12-01T10:00:00Z')
    expect(client.api_response.mock.calls.at(-1)![0]).toMatch(/\/corporations\/98000001\/refresh$/)
})

test('a pilot without access gets "Not authorised"', async () => {
    client.api_response.mockResolvedValue(json({ detail: 'Not authorised' }, 403))
    await expect(get_corporation_refresh('token', 98000001)).rejects.toThrow('Not authorised')
})

test('any other failure throws with the status', async () => {
    client.api_response.mockResolvedValue(json({ detail: 'Corporation not found' }, 404))
    await expect(get_corporation_refresh('token', 1)).rejects.toThrow('(404)')
})

test('queuing a refresh posts and returns the last read time', async () => {
    client.api_response.mockResolvedValue(json({ queued: true, esi_refreshed_at: null }))
    const data = await refresh_corporation('token', 98000001)
    expect(data).toEqual({ queued: true, esi_refreshed_at: null })
    expect(client.api_response.mock.calls.at(-1)![1]).toMatchObject({ method: 'POST' })
})

test('a refresh inside the cooldown returns queued false', async () => {
    client.api_response.mockResolvedValue(json({ queued: false, esi_refreshed_at: '2026-12-01T10:00:00Z' }))
    const data = await refresh_corporation('token', 98000001)
    expect(data.queued).toBe(false)
})

test('a refused refresh throws', async () => {
    client.api_response.mockResolvedValue(json({ detail: 'Not authorised' }, 403))
    await expect(refresh_corporation('token', 98000001)).rejects.toThrow('Refresh not queued (403)')
})
