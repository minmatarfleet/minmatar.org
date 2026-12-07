// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import Viewport from '@layouts/Viewport.astro'

// A page served with and without its trailing slash names one canonical URL (#3416).
async function canonical_for(path: string): Promise<string | undefined> {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Viewport, {
        props: { title: 'Freight', components: { modal: false } },
        request: new Request(`http://localhost:4321${path}`),
    })
    return html.match(/<link rel="canonical" href="([^"]+)"/)?.[1]
}

test('the slashless path names the slashed canonical URL', async () => {
    const without_slash = await canonical_for('/market/freight/calculator')
    const with_slash = await canonical_for('/market/freight/calculator/')
    expect(without_slash).toMatch(/\/market\/freight\/calculator\/$/)
    expect(without_slash).toBe(with_slash)
})

test('the tab title ends with the site name', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Viewport, {
        props: { title: 'Freight', components: { modal: false } },
        request: new Request('http://localhost:4321/market/freight/'),
    })
    expect(html).toContain('<title>Freight | Minmatar Fleet</title>')
})
