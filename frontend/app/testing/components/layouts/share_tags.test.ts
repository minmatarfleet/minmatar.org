// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import GuestsViewport from '@layouts/GuestsViewport.astro'
import Viewport from '@layouts/Viewport.astro'

async function head(layout: typeof Viewport, path: string, props: object) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(layout as never, {
        props: { title: 'Page', components: { modal: false }, ...props },
        request: new Request(`http://localhost:4321${path}`),
    })
    return (name: string) => html.match(new RegExp(`<meta (?:property|name)="${name}" content="([^"]*)"`))?.[1]
}

test.each([['Viewport', Viewport], ['GuestsViewport', GuestsViewport]])('%s gives every shared link a large picture and the red bar', async (_name, layout) => {
    const meta = await head(layout as typeof Viewport, '/friend/', {})
    expect(meta('og:site_name')).toBe('Minmatar Fleet · EVE Online')
    expect(meta('theme-color')).toBe('#b53620')
    expect(meta('twitter:card')).toBe('summary_large_image')
    expect(meta('og:image')).toMatch(/\/images\/link-previews\/home\.jpg$/)
    expect(meta('og:image:width')).toBe('1200')
    expect(meta('og:image:height')).toBe('630')
    expect(meta('og:image:alt')).toBe('Page')
})

test('the sign-in screen shows the page it leads to', async () => {
    const meta = await head(Viewport, '/redirects/auth_init/', { title: 'Fleet 1234', share_path: '/fleets/history/1234/' })
    expect(meta('og:image')).toMatch(/fleet\.jpg$/)
    expect(meta('og:description')).toBe('Sign in with EVE to see this fleet.')
})
