import { describe, expect, test, vi } from 'vitest'

vi.mock('@helpers/env', async (original) => ({
    ...(await original<object>()),
    get_app_url: (path = '') => `https://my.minmatar.org${path}`,
}))

import { site_return_path } from '@helpers/site_return'

// The page behind the proxy sees another origin than the site's public address.
const REQUEST = 'http://localhost:4321'

describe('site_return_path', () => {
    test('a path, or a full URL of this site, comes back as its path', () => {
        expect(site_return_path('/account', REQUEST)).toBe('/account')
        expect(site_return_path('https://my.minmatar.org/alliance/corporations/fl33t/#projects', REQUEST))
            .toBe('/alliance/corporations/fl33t/#projects')
        expect(site_return_path('http://localhost:4321/posts?x=1', REQUEST)).toBe('/posts?x=1')
    })

    test('anything that could leave the site is null', () => {
        const targets = [
            null, undefined, '', 'https://evil.example/', 'https://my.minmatar.org.evil.example/',
            'https://user@evil.example/', '//evil.example/', '/\\evil.example', '/.//evil.example',
            'javascript:alert(1)', 'data:text/html,x',
        ]
        for (const target of targets)
            expect(site_return_path(target as string, REQUEST), String(target)).toBeNull()
    })
})
