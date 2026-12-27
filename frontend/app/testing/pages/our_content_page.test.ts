// @vitest-environment node
//
// Our content: a tab per address, old addresses redirect, and posts are drawn
// with the page once they are cached.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import Latest from '@/pages/alliance/content.astro'
import Tab from '@/pages/alliance/content/[tab].astro'
import Partial from '@/pages/partials/our_content_component.astro'
import { reset_latest_posts_cache } from '@helpers/fetching/posts'

const TAGS = [
    { tag_id: 1, tag: 'Propaganda' },
    { tag_id: 2, tag: 'Metropolis' },
    { tag_id: 3, tag: 'Videos' },
]
const post = (post_id: number, title: string, tag_id: number) => ({
    post_id, state: 'published', title, slug: `post-${post_id}`, seo_description: '', image: `https://i.ytimg.com/vi/${post_id}/maxresdefault.jpg`,
    image_width: 1280, image_height: 720, date_posted: '2026-12-07T12:00:00Z', user_id: 1, author_character_id: null, author_character_name: null,
    tag_ids: [tag_id], tribe_group_ids: [],
})

let posts_status = 200

beforeEach(() => {
    posts_status = 200
    reset_latest_posts_cache(60_000)
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const url = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api'))
        if (url.pathname === '/api/users/me/gates')
            return new Response(JSON.stringify({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] }))
        if (url.pathname === '/api/blog/tags')
            return new Response(JSON.stringify(TAGS))
        if (url.pathname === '/api/blog/posts') {
            const posts = [post(7, 'Rifter poster', 1), post(8, 'Morning paper', 2), post(9, 'War film', 3)]
            return new Response(JSON.stringify(posts), { status: posts_status, headers: { 'x-total-count': '3' } })
        }
        return new Response('{}', { status: 404 })
    }))
})

afterEach(() => {
    reset_latest_posts_cache()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(component: any, path: string, params: Record<string, string> = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, { request: new Request(`http://site${path}`), params })
}

test('the page comes first and asks for its posts, then draws them itself once they are cached', async () => {
    const cold = await (await render(Latest, '/alliance/content/')).text()
    expect(cold).toContain('/partials/our_content_component/?tab=latest')
    expect(cold).not.toContain('War film')

    expect(await (await render(Partial, '/partials/our_content_component/?tab=latest')).text()).toContain('War film')

    const warm = await (await render(Latest, '/alliance/content/')).text()
    expect(warm).toContain('War film')
    expect(warm).not.toContain('/partials/our_content_component/')
})

test('a tab shows its own posts, narrowed to a series when asked', async () => {
    const newspapers = await (await render(Partial, '/partials/our_content_component/?tab=newspapers')).text()
    expect(newspapers).toContain('Morning paper')
    expect(newspapers).not.toContain('Rifter poster')

    const frontlines = await (await render(Partial, '/partials/our_content_component/?tab=newspapers&series=frontlines')).text()
    expect(frontlines).not.toContain('Morning paper')
})

test('old addresses redirect to where the posts are now, and an unknown one is a 404', async () => {
    const old = await render(Tab, '/alliance/content/Metropolis/', { tab: 'Metropolis' })
    expect([301, 302, 307, 308]).toContain(old.status)
    expect(old.headers.get('location')).toBe('/alliance/content/newspapers/?series=metropolis')
    expect((await render(Tab, '/alliance/content/Nonsense/', { tab: 'Nonsense' })).status).toBe(404)
})

test('when the posts cannot be loaded the partial says so instead of showing an empty tab', async () => {
    posts_status = 500
    const failed = await render(Partial, '/partials/our_content_component/?tab=posters')
    expect(await failed.text()).not.toContain('content-posts__section')
})
