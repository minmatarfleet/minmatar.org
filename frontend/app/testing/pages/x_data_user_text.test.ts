// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the page reads auth_token from it.)
//
// A post's title and excerpt reach the editor's Alpine x-data (TRB-12). They
// were pasted into JavaScript template literals, so a title with `${…}` ran
// as code for whoever opened the editor. They must arrive as data.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import * as jose from 'jose'

import PropagandaEditor from '@/pages/alliance/propaganda/[post_id]/editor.astro'
import PostEditor from '@/pages/posts/[post_id].astro'

const AUTH = `auth_token=${new jose.UnsecuredJWT({ user_id: 1, username: 'admin', is_superuser: true }).encode()}`
const TITLE = "Crawl post ${document.title='TITLE-XSS'} `tick"
const EXCERPT = "Excerpt ${alert(1)}"

const POST = {
    post_id: 399,
    title: TITLE,
    slug: 'crawl-post',
    date_posted: '2026-12-01T10:00:00Z',
    user_id: 7,
    state: 'draft',
    tag_ids: [1],
    seo_description: EXCERPT,
    content: 'Body',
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
        if (path === '/api/users/me/gates')
            return json({ features: [], legacy: { permissions: ['posts.add_evepost'] }, gate_source: 'legacy', led_corporations: [] })
        if (path === '/api/blog/posts/399') return json(POST)
        if (path === '/api/blog/tags') return json([{ tag_id: 1, tag: 'Propaganda' }])
        return json([])
    }))
})

afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

async function expect_title_and_excerpt_as_json(Page: any, url: string) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        params: { post_id: '399' },
        request: new Request(url, { headers: { cookie: AUTH } }),
    })
    const html = await response.text()

    expect(response.status).toBe(200)
    // The x-data attribute, decoded the way the browser hands it to Alpine.
    const x_data = html.match(/<form[^>]*x-data="([^"]*)"/)?.[1]
        ?.replace(/&(quot|#34);/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&')
    expect(x_data).toBeDefined()
    expect(x_data).toContain(`title: ${JSON.stringify(TITLE)}`)
    expect(x_data).toContain(`excerpt: ${JSON.stringify(EXCERPT)}`)
    expect(x_data).not.toContain('`${')
}

test("the propaganda editor passes the title and excerpt to Alpine as JSON", () => expect_title_and_excerpt_as_json(PropagandaEditor, 'http://localhost:4321/alliance/propaganda/399/editor'))
test("the post editor passes the title and excerpt to Alpine as JSON", () => expect_title_and_excerpt_as_json(PostEditor, 'http://localhost:4321/posts/399'))

// Same bug, reflected: the blueprint search box echoes ?blueprint_query= into
// x-data, so a crafted link ran script for whoever opened it.
import Blueprints from '@/pages/industry/blueprints.astro'
import BlueprintCopies from '@/pages/industry/blueprints/copies.astro'

async function expect_query_as_json(Page: any, path: string) {
    const query = "x');alert(document.domain);//"
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(Page, {
        request: new Request(`http://localhost:4321${path}?blueprint_query=${encodeURIComponent(query)}`),
    })
    const html = await response.text()
    const x_data = html.match(/blueprint_query: ([^\n]*),\n/)?.[1]
        ?.replace(/&(quot|#34);/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&')

    expect(x_data).toBe(JSON.stringify(query))
}

test("the blueprints page passes the search query to Alpine as JSON", () => expect_query_as_json(Blueprints, '/industry/blueprints'))
test("the blueprint copies page passes the search query to Alpine as JSON", () => expect_query_as_json(BlueprintCopies, '/industry/blueprints/copies'))
