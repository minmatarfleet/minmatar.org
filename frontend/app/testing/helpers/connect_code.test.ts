import { describe, expect, it } from 'vitest'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { connect_cookie_domain, new_connect_nonce } from '@helpers/connect_code'

describe('connect codes', () => {
    it('shares the nonce cookie between the site and the API on their parent domain', () => {
        expect(connect_cookie_domain('my.minmatar.org', 'api.minmatar.org')).toBe('minmatar.org')
    })

    it('keeps the cookie on the host when the site and API share it', () => {
        expect(connect_cookie_domain('localhost', 'localhost')).toBeUndefined()
        expect(connect_cookie_domain('127.0.0.1', 'api.minmatar.org')).toBeUndefined()
    })

    it('never sets the cookie for an unrelated API host', () => {
        expect(connect_cookie_domain('my.minmatar.org', 'api.example.com')).toBeUndefined()
    })

    it('makes a fresh 64-character nonce each time', () => {
        const a = new_connect_nonce()
        expect(a).toMatch(/^[0-9a-f]{64}$/)
        expect(new_connect_nonce()).not.toBe(a)
    })

    it('puts no session token in any connect URL', () => {
        const files: string[] = []
        const walk = (dir: string) => {
            for (const name of readdirSync(dir)) {
                const path = join(dir, name)
                if (statSync(path).isDirectory()) walk(path)
                else if (/\.(astro|ts)$/.test(name)) files.push(path)
            }
        }
        walk('src')
        const offenders = files.filter((f) => /[?&]token=\$\{/.test(readFileSync(f, 'utf8')))
        expect(offenders).toEqual([])
    })
})

describe('start_connect', () => {
    it('binds the code to this browser with an httpOnly nonce cookie', async () => {
        const { vi } = await import('vitest')
        vi.resetModules()
        const calls: { url: string, options: any }[] = []
        vi.doMock('@helpers/api.minmatar.org/client', () => ({
            api_request: async (url: string, options: any) => {
                calls.push({ url, options })
                return { code: 'one-time-code', expires_in: 120 }
            },
        }))
        vi.doMock('@helpers/env', () => ({ get_app_url: () => 'https://my.minmatar.org', get_internal_api_url: () => 'http://app:8000' }))
        const { start_connect, CONNECT_NONCE_COOKIE } = await import('@helpers/connect_code')
        const set: Record<string, { value: string, options: any }> = {}
        const cookies = { set: (name: string, value: string, options: any) => { set[name] = { value, options } } }

        const code = await start_connect(
            { cookies: cookies as any },
            'session-jwt',
            'https://api.minmatar.org',
        )

        expect(code).toBe('one-time-code')
        const cookie = set[CONNECT_NONCE_COOKIE]
        expect(cookie.options).toMatchObject({ httpOnly: true, sameSite: 'lax', path: '/', domain: 'minmatar.org' })
        expect(calls[0].url).toMatch(/\/api\/users\/connect-codes$/)
        expect(calls[0].options).toMatchObject({ method: 'POST', token: 'session-jwt', body: { nonce: cookie.value } })
        vi.doUnmock('@helpers/api.minmatar.org/client')
        vi.doUnmock('@helpers/env')
    })
})
