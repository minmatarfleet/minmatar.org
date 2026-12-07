// @vitest-environment node
//
// /alliance/content/<tag>/ shows that tag's feed with that tag's heading. A
// tab that isn't a post tag (Campaigns, Warzone Reports, Our guides) redirects
// to its own page, and an unknown tag is a 404, never the first tag's feed.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import Page from '@/pages/alliance/content/[tag].astro'
import Partial from '@/pages/partials/content_sections_component2.astro'

const TAGS = [
    { tag_id: 1, tag: 'Propaganda' },
    { tag_id: 2, tag: 'Metropolis' },
    { tag_id: 3, tag: 'Frontlines' },
    { tag_id: 4, tag: 'Dispatches' },
]

let requested: string[] = []

beforeEach(() => {
    requested = []
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const url = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api'))
        requested.push(`${url.pathname}${url.search}`)
        if (url.pathname === '/api/users/me/gates')
            return new Response(JSON.stringify({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] }))
        if (url.pathname === '/api/blog/tags')
            return new Response(JSON.stringify(TAGS))
        if (url.pathname === '/api/blog/posts')
            return new Response('[]', { headers: { 'x-total-count': '0' } })
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, url: string, params: Record<string, string> = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(url),
        params,
    })
}

test('the Metropolis tag page shows the Metropolis description', async () => {
    const response = await render(Page, 'http://localhost:4321/alliance/content/Metropolis', { tag: 'Metropolis' })
    const html = await response.text()

    expect(response.status).toBe(200)
    expect(html).toContain('Unbiased news from the Minmatar Republic.')
    expect(html).not.toContain('Endless scroll of memes and propaganda posters.')
    expect(requested).toContain('/api/blog/posts?tag_id=2')
})

test('the Campaigns tab links to the campaigns page', async () => {
    const response = await render(Page, 'http://localhost:4321/alliance/content/Frontlines', { tag: 'Frontlines' })
    const html = await response.text()

    expect(html).toContain('href="/campaigns/"')
    expect(html).toContain('href="/warzone/"')
    expect(html).toContain('href="/guides/"')
    expect(html).not.toContain('href="/alliance/content/Campaigns"')
})

test('an old Campaigns tag link redirects to the campaigns page', async () => {
    const response = await render(Page, 'http://localhost:4321/alliance/content/Campaigns', { tag: 'Campaigns' })

    expect(response.status).toBe(301)
    expect(response.headers.get('location')).toBe('/campaigns/')
    expect(requested.some(path => path.startsWith('/api/blog/posts'))).toBe(false)
})

test('an unknown tag answers 404 instead of the first tag feed', async () => {
    const response = await render(Page, 'http://localhost:4321/alliance/content/Nonsense', { tag: 'Nonsense' })

    expect(response.status).toBe(404)
    expect(requested.some(path => path.startsWith('/api/blog/posts'))).toBe(false)
})

test('the retry partial shows the tag from its query string', async () => {
    const response = await render(Partial, 'http://localhost:4321/partials/content_sections_component2?state=published&tag=Frontlines')
    const html = await response.text()

    expect(response.status).toBe(200)
    expect(requested).toContain('/api/blog/posts?tag_id=3')
    expect(html).toContain('The Minmatar Feet Alliance wartime bulletin.')
})
