import { describe, expect, it } from 'vitest'

import {
    EXTERNAL_GUILD_RESULTS,
    external_guild_result,
    local_return_url,
    with_external_guild_result,
} from '@helpers/external_guild_join'
import { ui } from '@i18n/ui'

const ORIGIN = 'https://my.minmatar.org'

describe('external_guild_result', () => {
    it('shows a pending-membership message when the pilot has no seat', () => {
        const result = external_guild_result(new URLSearchParams('external_guild=no_seat'))

        expect(result?.title).toBe('external_guild.no_seat.title')
        expect(result?.error_id).toBeNull()
    })

    it('covers every code the backend sends', () => {
        const backend_codes = [
            // GET /api/tribes/external-guild/join
            'misconfigured', 'no_binding', 'no_seat', 'seat_status',
            // GET /api/tribes/external-guild/callback
            'joined', 'expired', 'denied', 'exchange_failed', 'no_user', 'discord_mismatch', 'join_failed',
        ]

        for (const code of backend_codes)
            expect(external_guild_result(new URLSearchParams({ external_guild: code }))).not.toBeNull()
    })

    it('has an English string for every message key', () => {
        for (const keys of Object.values(EXTERNAL_GUILD_RESULTS)) {
            expect(ui.en[keys.title]).toBeTruthy()
            expect(ui.en[keys.content]).toBeTruthy()
        }
    })

    it('falls back to the generic failure for a refusal without a code', () => {
        expect(external_guild_result(new URLSearchParams('external_guild=join_failed'))?.title)
            .toBe('external_guild.failed.title')
    })

    it('ignores pages without a result and unknown codes', () => {
        expect(external_guild_result(new URLSearchParams(''))).toBeNull()
        expect(external_guild_result(new URLSearchParams('external_guild=toString'))).toBeNull()
    })

    it('keeps an error id only when it looks like one', () => {
        expect(external_guild_result(new URLSearchParams('external_guild=denied&id=ab3k9-x7m2q'))?.error_id)
            .toBe('ab3k9-x7m2q')
        expect(external_guild_result(new URLSearchParams('external_guild=denied&id=<img src=x onerror=alert(1)>'))?.error_id)
            .toBeNull()
    })
})

describe('local_return_url', () => {
    it('keeps a path on this site', () => {
        expect(local_return_url('/alliance/tribes/3/7/?tab=about#x', ORIGIN)).toBe('/alliance/tribes/3/7/?tab=about#x')
        expect(local_return_url(`${ORIGIN}/alliance/tribes/`, ORIGIN)).toBe('/alliance/tribes/')
    })

    it('refuses other hosts and missing values', () => {
        expect(local_return_url('https://evil.example/', ORIGIN)).toBeNull()
        expect(local_return_url('//evil.example/path', ORIGIN)).toBeNull()
        expect(local_return_url('javascript:alert(1)', ORIGIN)).toBeNull()
        expect(local_return_url(null, ORIGIN)).toBeNull()
    })

    it('refuses a path that resolves to another host', () => {
        expect(local_return_url('/.//evil.example/path', ORIGIN)).toBeNull()
        expect(local_return_url(`${ORIGIN}/x/..//evil.example`, ORIGIN)).toBeNull()
        expect(local_return_url('/\\evil.example/path', ORIGIN)).toBeNull()
    })
})

describe('with_external_guild_result', () => {
    it('adds the code and keeps the existing query', () => {
        expect(with_external_guild_result('/alliance/tribes/?tribe=pulse', 'no_seat', ORIGIN))
            .toBe('/alliance/tribes/?tribe=pulse&external_guild=no_seat')
    })
})
