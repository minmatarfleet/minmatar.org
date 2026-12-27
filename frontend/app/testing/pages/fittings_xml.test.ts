import { afterEach, describe, expect, it, vi } from 'vitest'
import { GET } from '@/pages/api/fittings/fittings.xml'

// The website passes the API's file through under a dated name (#3984).
function call(query: string) {
    const url = new URL(`http://localhost/api/fittings/fittings.xml${query}`)
    return GET({ url } as unknown as Parameters<typeof GET>[0]) as Promise<Response>
}

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

describe('fittings XML route', () => {
    it('passes the chosen fits through as a download', async () => {
        const fetch = vi.fn(async (_url: string) => new Response('<fittings count="2" />', { status: 200 }))
        vi.stubGlobal('fetch', fetch)
        const response = await call('?ids=7&ids=9')
        expect(response.status).toBe(200)
        expect(response.headers.get('Content-Type')).toContain('application/xml')
        expect(response.headers.get('Content-Disposition')).toMatch(/^attachment; filename="minmatar-fleet-fits-\d{8}\.xml"$/)
        expect(await response.text()).toBe('<fittings count="2" />')
        expect(String(fetch.mock.calls[0][0])).toMatch(/\/api\/fittings\/xml\?ids=7&ids=9$/)
    })

    it('is 404 for ids that are not numbers, and when no fit is left', async () => {
        const fetch = vi.fn(async () => new Response('{"detail":"No fits to download"}', { status: 404 }))
        vi.stubGlobal('fetch', fetch)
        expect((await call('?ids=7&ids=x')).status).toBe(404)
        expect(fetch).not.toHaveBeenCalled()
        expect((await call('?ids=7')).status).toBe(404)
    })

    it('is 502 when the API fails', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {})
        vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
        expect((await call('')).status).toBe(502)
    })
})
