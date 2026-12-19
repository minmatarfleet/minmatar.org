// @vitest-environment node
// The API's Location decides where the pilot lands after a Discord join; only a page of this site is followed.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, expect, test, vi } from 'vitest'

import Page from '@/pages/redirects/external_guild_callback.astro'

afterEach(() => vi.unstubAllGlobals())

async function location_for(upstream_location: string | null) {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(null, {
        status: 302,
        headers: upstream_location ? { location: upstream_location } : {},
    })))
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request('http://localhost:4321/redirects/external_guild_callback?state=s&code=c'),
    })
    return response.headers.get('location') ?? ''
}

test('follows a page of this site', async () => {
    const location = await location_for('/alliance/tribes/1/2/?external_guild=joined')
    expect(location).toContain('/alliance/tribes/1/2/?external_guild=joined')
})

test.each([
    'https://evil.example/x',
    '//evil.example/x',
    'javascript:alert(1)',
])('never follows %s', async (target) => {
    const location = await location_for(target)
    expect(location).not.toMatch(/(^|\/\/)evil\.example/)
    expect(location).not.toContain('javascript:')
    expect(location).toContain('external_guild=join_failed')
})

test('a hostless http: address stays on this site', async () => {
    const location = await location_for('http:evil.example/x')
    expect(location).not.toMatch(/^https?:\/\/evil/)
})

test('no Location from the API is the failure page', async () => {
    expect(await location_for(null)).toContain('external_guild=join_failed')
})
