// @vitest-environment node
// A search result opens a guide at the part it names (#3804), so every part must be on its page under that id.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterAll, beforeAll, expect, test, vi } from 'vitest'

import MarkdownGuide from '@/pages/learning/guides/[name].astro'
import { guide_parts } from '@/data/guides/parts'
import { guidePath } from '@/data/guides/urls'

type Page = { default: typeof MarkdownGuide }
const own_pages = import.meta.glob<Page>('/src/pages/learning/guides/*/index.astro')

beforeAll(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 404 })))
})

afterAll(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
})

test('every guide in the search has parts to open', () => {
    expect(guide_parts().length).toBeGreaterThan(20)
})

test.each(guide_parts().map(({ guide, parts }) => ({ slug: guide.slug, parts })))('$slug has every part the search links to', async ({ slug, parts }) => {
    const own = own_pages[`/src/pages/learning/guides/${slug}/index.astro`]
    const page = own ? (await own()).default : MarkdownGuide
    const container = await AstroContainer.create()
    const html = await container.renderToString(page, {
        params: { name: slug },
        request: new Request(`http://localhost:4321${guidePath(slug)}`),
    })
    const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map(([, id]) => id))
    expect(parts.map(({ id }) => id).filter((id) => !ids.has(id))).toEqual([])
    expect(new Set(parts.map(({ id }) => id)).size).toBe(parts.length)
})
