import { afterEach, describe, expect, it, vi } from 'vitest'
import { GET } from '@/pages/api/mentors/calendar.ics'

// The website passes the API's .ics through; the key is the API's to check (#3191).
function call(query: string) {
    const url = new URL(`http://localhost/api/mentors/calendar.ics${query}`)
    return GET({ url } as unknown as Parameters<typeof GET>[0]) as Promise<Response>
}

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

describe('mentor calendar .ics route', () => {
    it('passes the file through as text/calendar', async () => {
        const fetch = vi.fn(async (_url: string) => new Response('BEGIN:VCALENDAR\r\n', { status: 200 }))
        vi.stubGlobal('fetch', fetch)
        const response = await call('?request=7&key=abc')
        expect(response.status).toBe(200)
        expect(response.headers.get('Content-Type')).toContain('text/calendar')
        expect(response.headers.get('Content-Disposition')).toContain('mentor-class-7.ics')
        expect(await response.text()).toBe('BEGIN:VCALENDAR\r\n')
        expect(String(fetch.mock.calls[0][0])).toContain('/requests/7/calendar?key=abc')
    })

    it('is 404 for a wrong key or a missing request', async () => {
        vi.stubGlobal('fetch', vi.fn(async () => new Response('{"detail":"Class not found."}', { status: 404 })))
        expect((await call('?request=7&key=wrong')).status).toBe(404)
        expect((await call('?key=abc')).status).toBe(404)
    })

    it('is 502 when the API fails', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {})
        vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
        expect((await call('?request=7&key=abc')).status).toBe(502)
    })
})
