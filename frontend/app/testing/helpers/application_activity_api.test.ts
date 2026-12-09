// @vitest-environment node
import { beforeEach, expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn() }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_application_activity } from '@helpers/api.minmatar.org/applications'

beforeEach(() => client.api_request.mockReset())

test("an application's activity is read as the viewer, and a refusal is not an error", async () => {
    await get_application_activity('token', 98726134, 12)

    const [url, options] = client.api_request.mock.calls[0]
    expect(url.split('/api/applications/')[1]).toBe('corporations/98726134/applications/12/activity')
    expect(options.token).toBe('token')
    expect(options.allow).toEqual([403, 404])
})
