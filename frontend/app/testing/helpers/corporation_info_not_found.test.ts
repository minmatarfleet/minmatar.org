import { afterEach, describe, expect, it, vi } from 'vitest'

import { get_corporation_info } from '@helpers/api.minmatar.org/corporations'

function mock_fetch(response: Response) {
    vi.stubGlobal('fetch', vi.fn(async () => response))
}

describe('get_corporation_info', () => {
    afterEach(() => {
        vi.unstubAllGlobals()
    })

    it('is null for an unknown corporation, so the pages answer 404', async () => {
        mock_fetch(new Response(JSON.stringify({ detail: 'Corporation not found' }), { status: 404 }))

        expect(await get_corporation_info(1)).toBeNull()
    })

    it('still throws on a 502, so it stays an error rather than a 404', async () => {
        mock_fetch(new Response('bad gateway', { status: 502 }))

        await expect(get_corporation_info(1)).rejects.toThrow(/^Error fetching corporation: /)
    })
})
