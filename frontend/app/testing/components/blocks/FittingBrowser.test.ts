// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import FittingBrowser from '@components/blocks/FittingBrowser.astro'

const render = async (area: string | null) => {
    const container = await AstroContainer.create()
    return container.renderToString(FittingBrowser as any, {
        props: { fits: [], area, query: '' },
        slots: { search: '<input type="search" />' },
        request: new Request('http://localhost/ships/fittings/'),
    })
}

test('the search is the first line under the tabs (#4127)', async () => {
    const html = await render('pve')
    const tabs = html.indexOf('section-tabs-bar')
    expect(tabs).toBeGreaterThan(-1)
    expect(html.indexOf('type="search"')).toBeGreaterThan(html.lastIndexOf('</nav>'))
    expect(html.indexOf('type="search"')).toBeLessThan(html.indexOf('fitting-browser__list'))
})

test('before an area is picked, it is over the areas', async () => {
    const html = await render(null)
    expect(html).not.toContain('section-tabs-bar')
    expect(html.indexOf('type="search"')).toBeGreaterThan(-1)
    expect(html.indexOf('type="search"')).toBeLessThan(html.indexOf('fitting-browser__tiles'))
})
