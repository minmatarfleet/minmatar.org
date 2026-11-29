// @vitest-environment node
import { describe, expect, test } from 'vitest'
import { allowed_origins, is_cross_site_write } from '@helpers/same_origin'

const SITE = 'https://my.minmatar.org'
const PARTIAL = 'http://my.minmatar.org/partials/account_deletion_component/?view=confirm&action=delete'

const request = (method: string, headers: Record<string, string> = {}, url = PARTIAL) =>
    new Request(url, { method, headers })

describe('cross-site write guard', () => {
    test('reads are never refused, wherever they come from', () => {
        expect(is_cross_site_write(request('GET', { origin: 'https://evil.example', 'sec-fetch-site': 'cross-site' }), SITE)).toBe(false)
        expect(is_cross_site_write(request('HEAD', { origin: 'https://evil.example' }), SITE)).toBe(false)
    })

    test('a form another site submits is refused', () => {
        expect(is_cross_site_write(request('POST', { origin: 'https://evil.example', 'sec-fetch-site': 'cross-site' }), SITE)).toBe(true)
        expect(is_cross_site_write(request('DELETE', { origin: 'https://evil.example' }), SITE)).toBe(true)
        expect(is_cross_site_write(request('POST', { origin: 'null' }), SITE)).toBe(true)
    })

    test('without an Origin, Sec-Fetch-Site decides', () => {
        expect(is_cross_site_write(request('POST', { 'sec-fetch-site': 'cross-site' }), SITE)).toBe(true)
        expect(is_cross_site_write(request('POST', { 'sec-fetch-site': 'same-site' }), SITE)).toBe(true)
        expect(is_cross_site_write(request('POST', { 'sec-fetch-site': 'same-origin' }), SITE)).toBe(false)
        expect(is_cross_site_write(request('POST', { 'sec-fetch-site': 'none' }), SITE)).toBe(false)
    })

    test('the site itself, an htmx POST and a page form post pass behind the proxy', () => {
        // The proxy forwards http:// to Astro while the page was loaded over https://.
        expect(is_cross_site_write(request('POST', { origin: SITE, 'hx-request': 'true', host: 'my.minmatar.org' }), SITE)).toBe(false)
        expect(is_cross_site_write(request('POST', { origin: 'https://my.minmatar.org', host: 'my.minmatar.org' }), undefined)).toBe(false)
        expect(is_cross_site_write(request('POST', { origin: 'http://localhost:4321' }, 'http://localhost:4321/fleets/add'), SITE)).toBe(false)
    })

    test('requests without browser headers are not forged forms', () => {
        expect(is_cross_site_write(request('POST'), SITE)).toBe(false)
    })

    test('forwarded host and proto name the public origin', () => {
        const origins = allowed_origins(request('POST', { 'x-forwarded-host': 'staging.minmatar.org', 'x-forwarded-proto': 'https' }, 'http://app:4321/x'), undefined)
        expect(origins.has('https://staging.minmatar.org')).toBe(true)
        expect(origins.has('http://app:4321')).toBe(true)
    })
})
