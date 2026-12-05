// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { set_corporation_member_status_bulk } from '@helpers/api.minmatar.org/corporations'

test('a bulk change is one POST with the picked characters', async () => {
    client.api_request.mockResolvedValue({ queued: 2, results: [] })

    expect(await set_corporation_member_status_bulk('token', 98000001, 'leave', [101, 102])).toMatchObject({ queued: 2 })

    const [url, options] = client.api_request.mock.calls.at(-1)!
    expect(url).toMatch(/\/corporations\/98000001\/members\/status\/bulk$/)
    expect(options).toMatchObject({ method: 'POST', token: 'token', body: { action: 'leave', character_ids: [101, 102] } })
})
