// @vitest-environment node
/**
 * /learning/ (in the navbar) is the Learning Center. /learning-center/ was the
 * same page and redirects there; /guides/ is its own landing for "guides"
 * queries, keeps its own canonical URL, and starts its trail at /learning/.
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: '', user: null }),
}))

import LearningCenter from '../../src/pages/learning-center/index.astro'
import Guides from '../../src/pages/guides/index.astro'

async function render(component: typeof Guides, path: string): Promise<string> {
    const container = await AstroContainer.create()
    return container.renderToString(component, { request: new Request(`http://localhost:4321${path}`) })
}

// An <a href="/learning/"> whose own text is Open Learning.
const OPEN_LEARNING = /<a[^>]*href="\/learning\/"[^>]*>(?:(?!<\/a>)[\s\S])*Open Learning/
const canonical = (html: string) => html.match(/<link rel="canonical" href="([^"]+)"/)?.[1]
const crumb_hrefs = (html: string) => {
    const nav = html.match(/<nav[^>]*breadcrumb[\s\S]*?<\/nav>/i)?.[0] ?? ''
    return [...nav.matchAll(/href="([^"]+)"/g)].map((match) => match[1])
}

test('/learning-center/ moved to /learning/ for good', async () => {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(LearningCenter, { request: new Request('http://localhost:4321/learning-center/') })
    expect(response.status).toBe(301)
    expect(response.headers.get('location')).toBe('/learning/')
})

test('the guides landing keeps its own canonical URL', async () => {
    const html = await render(Guides, '/guides/')
    expect(canonical(html)).toMatch(/\/guides\/$/)
})

test('the guides landing starts its trail at /learning/ and links to it', async () => {
    const html = await render(Guides, '/guides/')
    expect(crumb_hrefs(html)[0]).toBe('/learning/')
    expect(html).toMatch(OPEN_LEARNING)
})
