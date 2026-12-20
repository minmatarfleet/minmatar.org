import { afterEach, describe, expect, it, vi } from 'vitest'

import { create_campaign_timer_token, get_campaign_timer_tokens } from '@helpers/api.minmatar.org/campaigns'

/** Settings > Timer API (#3573): list and mint a campaign's timer tokens. */
describe('campaign timer token requests', () => {
    afterEach(() => {
        vi.unstubAllGlobals()
        vi.restoreAllMocks()
    })

    function stub_fetch(body: unknown) {
        const fetch_mock = vi.fn(async () => new Response(JSON.stringify(body), { status: 200 }))
        vi.stubGlobal('fetch', fetch_mock)
        vi.spyOn(console, 'log').mockImplementation(() => {})
        return fetch_mock
    }

    function last_call(fetch_mock: ReturnType<typeof stub_fetch>) {
        return fetch_mock.mock.calls.at(-1) as unknown as [string, RequestInit]
    }

    it('lists the tokens with the pilot login', async () => {
        const fetch_mock = stub_fetch([])
        expect(await get_campaign_timer_tokens('spw', 'jwt')).toEqual([])
        const [url, init] = last_call(fetch_mock)
        expect(url).toMatch(/\/api\/campaigns\/spw\/timer-tokens$/)
        expect(new Headers(init.headers).get('Authorization')).toBe('Bearer jwt')
    })

    it('mints a token for a party and returns it once', async () => {
        const fetch_mock = stub_fetch({ token: 'mtt_abc', row: { id: 1 } })
        const created = await create_campaign_timer_token('spw', 'jwt', 7, 'Their bot')
        expect(created.token).toBe('mtt_abc')
        const [url, init] = last_call(fetch_mock)
        expect(url).toMatch(/\/api\/campaigns\/spw\/timer-tokens$/)
        expect(init.method).toBe('POST')
        expect(JSON.parse(String(init.body))).toEqual({ party_id: 7, label: 'Their bot' })
    })
})
