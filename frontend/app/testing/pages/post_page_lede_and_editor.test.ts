// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the editor reads auth_token from it.)
//
// Post pages and the post editor, from the 2026-12-05 crawl (#3417): the lede
// repeated the H1, the editor had no way to the published post, and its tag
// and group pickers were bare "groups:" text.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { Window } from 'happy-dom'

import PostPage from '@/pages/alliance/propaganda/[post_id].astro'
import PostEditor from '@/pages/posts/[post_id].astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'admin', is_superuser: true }).encode()}`

let post: Record<string, unknown>

beforeEach(() => {
    post = {
        post_id: 399,
        title: 'CVA blinks first',
        slug: 'cva-blinks-first',
        date_posted: '2026-12-01T10:00:00Z',
        user_id: 7,
        state: 'published',
        tag_ids: [1],
        seo_description: 'CVA blinks first.',
        content: 'Body',
        author_character_id: 1,
        author_character_name: 'Author',
        members_only: false,
        host_group: null,
        tribe_group_ids: [],
    }
    vi.spyOn(console, 'log').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async (input: string) => {
        const path = new URL(String(input).replace(/^"?DUMMY-VALUE"?/, 'http://api')).pathname
        const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
        if (path === '/api/blog/posts/399') return json(post)
        if (path === '/api/blog/tags') return json([{ tag_id: 1, tag: 'Propaganda' }])
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: ['posts.add_evepost'] }, gate_source: 'legacy', led_corporations: [] })
        return json([])
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function render(Page: any, url: string, post_id: string) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { post_id },
        request: new Request(url, { headers: { cookie: AUTH } }),
    })
    return { status: response.status, doc: new new Window().DOMParser().parseFromString(await response.text(), 'text/html') as unknown as Document }
}

test('a lede that only repeats the title is left out', async () => {
    const { status, doc } = await render(PostPage, 'http://localhost:4321/alliance/propaganda/cva-blinks-first-399/', 'cva-blinks-first-399')

    expect(status).toBe(200)
    expect(doc.querySelector('.excerpt')).toBeNull()
})

test('a lede that says more than the title stays', async () => {
    post.seo_description = 'CVA blinks first in Sosala, and the Fortizar falls.'
    const { doc } = await render(PostPage, 'http://localhost:4321/alliance/propaganda/cva-blinks-first-399/', 'cva-blinks-first-399')

    expect(doc.querySelector('.excerpt')?.textContent).toContain('the Fortizar falls')
})

test('the editor of a published post links to the post as readers see it', async () => {
    const { status, doc } = await render(PostEditor, 'http://localhost:4321/posts/399', '399')
    const view = [...doc.querySelectorAll('.page-foot a')].find((link) => link.textContent?.trim() === 'View')

    expect(status).toBe(200)
    expect(view?.getAttribute('href')).toBe('/alliance/propaganda/cva-blinks-first-399')
})

test('the editor of a draft has no View link', async () => {
    post.state = 'draft'
    const { status, doc } = await render(PostEditor, 'http://localhost:4321/posts/399', '399')

    expect(status).toBe(200)
    expect([...doc.querySelectorAll('.page-foot a')].some((link) => link.textContent?.trim() === 'View')).toBe(false)
})

test('the tag picker is a labelled group of checkboxes', async () => {
    const { doc } = await render(PostEditor, 'http://localhost:4321/posts/399', '399')
    const legend = doc.querySelector('fieldset.post-editor-field legend')

    expect(legend?.textContent).toBe('Post tags')
    expect(legend?.closest('fieldset')?.querySelector('input[name="tag_ids"]')).not.toBeNull()
})
