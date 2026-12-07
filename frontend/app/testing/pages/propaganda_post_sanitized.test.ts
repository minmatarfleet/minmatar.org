// Any member can publish a post, and /alliance/propaganda/{id}/ is public
// (TRB-11): HTML in the post's body or excerpt must not run script.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import Page from '@/pages/alliance/propaganda/[post_id].astro'

const POST = {
    post_id: 399,
    title: 'Crawl post',
    slug: 'crawl-post',
    date_posted: '2026-12-01T10:00:00Z',
    user_id: 7,
    state: 'published',
    tag_ids: [1],
    seo_description: 'Excerpt <img src=x onerror="document.title=\'EXCERPT-XSS\'">',
    content: 'Body <img src=y onerror="document.title=\'BODY-XSS\'">\n\n<script>alert(1)</script>\n\n**kept**',
    author_character_id: 1,
    author_character_name: 'Author',
    members_only: false,
    host_group: null,
    tribe_group_ids: [],
}

beforeEach(() => {
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/blog/posts/399') return json(POST)
        if (path === '/api/blog/tags') return json([{ tag_id: 1, tag: 'Propaganda' }])
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: [] }, gate_source: 'legacy', led_corporations: [] })
        return json([])
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

test('a post renders its Markdown without the script a writer put in it', async () => {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { post_id: 'crawl-post-399' },
        request: new Request('http://localhost:4321/alliance/propaganda/crawl-post-399/'),
    })
    const html = await response.text()

    const doc = new DOMParser().parseFromString(html, 'text/html')

    expect(response.status).toBe(200)
    expect(doc.querySelector('.prose strong')?.textContent).toBe('kept')
    expect(doc.querySelectorAll('[onerror]')).toHaveLength(0)
    expect([...doc.querySelectorAll('script')].some((s) => s.textContent?.includes('alert(1)'))).toBe(false)
})
