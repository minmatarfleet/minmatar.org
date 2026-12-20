import { afterEach, describe, expect, it, vi } from 'vitest'

import { remove_subscription } from '@helpers/api.minmatar.org/notifications'

describe('remove_subscription', () => {
    afterEach(() => vi.unstubAllGlobals())

    it('removes the pilot\'s own subscription with their token and no shared secret', async () => {
        const fetch_mock = vi.fn(async () => new Response(null, { status: 204 }))
        vi.stubGlobal('fetch', fetch_mock)

        await expect(remove_subscription('pilot-token', 7)).resolves.toBe(7)

        const [url, init] = fetch_mock.mock.calls[0] as unknown as [string, RequestInit]
        expect(url).toMatch(/\/api\/subscriptions\/7$/)
        expect(url).not.toContain('code=')
        expect(init.method).toBe('DELETE')
        expect(JSON.stringify(init.headers)).toContain('pilot-token')
    })
})
