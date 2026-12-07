// @vitest-environment node
/**
 * /learning/ (in the navbar) is the Learning hub (#3416). The two SEO landings
 * start their trail at it and link to it. /learning-center/ shows the same hub
 * UI, so its canonical URL is /learning/; /guides/ is its own landing for
 * "guides" queries and keeps its own canonical URL.
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: '', user: null }),
}))
vi.mock('@helpers/api.minmatar.org/learning', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/learning')>()),
    get_learning_certificates: vi.fn(async () => []),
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

test('the Learning Center landing points its canonical URL at /learning/', async () => {
    const html = await render(LearningCenter, '/learning-center/')
    expect(canonical(html)).toMatch(/\/learning\/$/)
})

test('the Learning Center landing starts its trail at /learning/ and links to it', async () => {
    const html = await render(LearningCenter, '/learning-center/')
    expect(crumb_hrefs(html)[0]).toBe('/learning/')
    expect(html).toMatch(OPEN_LEARNING)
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
