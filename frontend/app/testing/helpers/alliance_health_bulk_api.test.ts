// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import {
    get_alliance_health_status_history,
    pasted_health_names,
    post_alliance_health_status_bulk,
} from '@helpers/api.minmatar.org/alliance_health'

test('a bulk change is one POST with the picked and pasted pilots', async () => {
    client.api_request.mockResolvedValue({ action: 'leave', queued: 1, results: [] })
    const body = { action: 'leave' as const, reason: 'Gone quiet', user_ids: [7], names: ['Vosk Arran'] }

    expect(await post_alliance_health_status_bulk('token', body)).toMatchObject({ queued: 1 })

    const [url, options] = client.api_request.mock.calls.at(-1)!
    expect(url).toMatch(/\/status\/bulk$/)
    expect(options).toMatchObject({ method: 'POST', token: 'token', body })
})

test("a pilot's status history is read by user id", async () => {
    client.api_request.mockResolvedValue({ user_id: 7, entries: [] })

    await get_alliance_health_status_history('token', 7)

    expect(client.api_request.mock.calls.at(-1)![0]).toMatch(/\/status\/history\?user_id=7$/)
})

test('pasted names are one per line, blanks dropped', () => {
    expect(pasted_health_names(' Vosk Arran \r\n\r\nTeysha Redblade\n')).toEqual(['Vosk Arran', 'Teysha Redblade'])
})
