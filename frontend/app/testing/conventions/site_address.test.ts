// Behind the proxy, Astro takes the address of a request (`Astro.url`) from its headers only for a
// host the config names; any other becomes localhost. Share links, invoice links and sign-in
// returns are built from it.
import { createRequest } from 'astro/app/node'
import { expect, test } from 'vitest'
import config from '../../astro.config.mjs'

function address(headers: Record<string, string>): string {
    const request = {
        method: 'GET',
        url: '/fleets/',
        headers,
        socket: { encrypted: false, remoteAddress: '127.0.0.1', on() {} },
        on() {},
    }
    return createRequest(request as any, { allowedDomains: config.security?.allowedDomains, port: 4321 } as any).url
}

test('the site behind its proxy is https://my.minmatar.org', () => {
    expect(address({ host: 'my.minmatar.org', 'x-forwarded-proto': 'https' }))
        .toBe('https://my.minmatar.org/fleets/')
})

test('the port the proxy listens on never ends up in the address', () => {
    expect(address({ host: 'my.minmatar.org', 'x-forwarded-proto': 'https', 'x-forwarded-port': '80' }))
        .toBe('https://my.minmatar.org/fleets/')
})

test('a host the config does not name is never used', () => {
    for (const host of ['example.com', 'my.minmatar.org.example.com'])
        expect(address({ host, 'x-forwarded-host': host, 'x-forwarded-proto': 'https' })).not.toContain('example.com')
})
