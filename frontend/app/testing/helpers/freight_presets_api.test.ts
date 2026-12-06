// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_request: vi.fn(async () => []) }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_request: client.api_request,
}))

import { get_freight_presets } from '@helpers/api.minmatar.org/freights'

test('the presets are asked as the viewer, so shadow route ends follow their access', async () => {
    await get_freight_presets('token')
    const [url, options] = client.api_request.mock.calls[0] as unknown as [string, { token: string }]
    expect(url.endsWith('/api/freight/presets')).toBe(true)
    expect(options.token).toBe('token')
})
