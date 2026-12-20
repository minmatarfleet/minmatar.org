import { afterEach, describe, expect, it, vi } from 'vitest'

import { post_buyback_appraisal, post_buyback_stock_fill } from '@helpers/api.minmatar.org/buybacks'
import { analize_log } from '@helpers/api.minmatar.org/combatlog'
import { get_planner_invention_quote } from '@helpers/api.minmatar.org/industry'

const VISITOR = { 'X-Forwarded-For': '203.0.113.9' }

function mock_fetch() {
    const fetch_mock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', fetch_mock)
    return fetch_mock
}

function sent_headers(fetch_mock: ReturnType<typeof mock_fetch>) {
    return new Headers(fetch_mock.mock.calls[0][1]?.headers as HeadersInit)
}

describe('visitor address on rate-limited API routes', () => {
    afterEach(() => vi.unstubAllGlobals())

    it('is sent with a buyback appraisal', async () => {
        const fetch_mock = mock_fetch()
        await post_buyback_appraisal('Tritanium 1', VISITOR)
        expect(sent_headers(fetch_mock).get('x-forwarded-for')).toBe('203.0.113.9')
    })

    it('is sent with a buyback stock fill', async () => {
        const fetch_mock = mock_fetch()
        await post_buyback_stock_fill('Tritanium 1', 'stockpile', { headers: VISITOR })
        expect(sent_headers(fetch_mock).get('x-forwarded-for')).toBe('203.0.113.9')
    })

    it('is sent with a combat log analysis', async () => {
        const fetch_mock = mock_fetch()
        await analize_log('log', false, undefined, VISITOR)
        expect(sent_headers(fetch_mock).get('x-forwarded-for')).toBe('203.0.113.9')
    })

    it('is sent with an invention quote', async () => {
        const fetch_mock = mock_fetch()
        await get_planner_invention_quote(1, { quantity: 1, facility_key: 'amamake', decryptor: 'auto' }, VISITOR)
        expect(sent_headers(fetch_mock).get('x-forwarded-for')).toBe('203.0.113.9')
    })

    it('is left out when no address is given', async () => {
        const fetch_mock = mock_fetch()
        await post_buyback_appraisal('Tritanium 1')
        expect(sent_headers(fetch_mock).has('x-forwarded-for')).toBe(false)
    })
})
