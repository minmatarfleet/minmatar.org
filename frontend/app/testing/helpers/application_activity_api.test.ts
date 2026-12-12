// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

const exits = vi.hoisted(() => ({ get_application_history: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/exits', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/exits')>()),
    get_application_history: exits.get_application_history,
}))

import { get_application_activity } from '@helpers/api.minmatar.org/applications'
import { get_application_recruiter_context } from '@helpers/fetching/applications'

beforeEach(() => {
    client.api_request.mockReset()
    exits.get_application_history.mockReset()
})

test("an application's activity is read as the viewer, and a refusal is not an error", async () => {
    await get_application_activity('token', 98726134, 12)

    const [url, options] = client.api_request.mock.calls[0]
    expect(url.split('/api/applications/')[1]).toBe('corporations/98726134/applications/12/activity')
    expect(options.token).toBe('token')
    expect(options.allow).toEqual([403, 404])
})

test('recruiter context enables activity when history succeeds or fails transiently, and hides it on refusal', async () => {
    exits.get_application_history.mockResolvedValueOnce([])
    expect(await get_application_recruiter_context('token', 12)).toEqual({ history: [], show_activity: true })

    exits.get_application_history.mockResolvedValueOnce(null)
    expect(await get_application_recruiter_context('token', 12)).toEqual({ history: null, show_activity: false })

    exits.get_application_history.mockRejectedValueOnce(new Error('timeout'))
    expect(await get_application_recruiter_context('token', 12)).toEqual({ history: null, show_activity: true })
})
