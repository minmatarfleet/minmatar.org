// @vitest-environment node
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import FittingBrowseCard from '@components/blocks/FittingBrowseCard.astro'
import FittingBrowser from '@components/blocks/FittingBrowser.astro'

const render = async (area: string) => {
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

test('the ship fills the card, with a picture sharp enough for its size (#4177)', async () => {
    const container = await AstroContainer.create()
    const fit = { id: 1, name: 'AC Rifter', full_name: 'AC Rifter', ship_id: 587, areas: ['solo'], size: 'frigate', style: 'Brawl', ship_type: 'Frigate', new_player: false, search: 'ac rifter' }
    const html = await container.renderToString(FittingBrowseCard as any, { props: { fit } })
    expect(html).toMatch(/fitting-card__art[^>]*>\s*<img src="[^"]*\/types\/587\/render\?size=512" alt=""[^>]*loading="lazy"/)
})

test('a carrier in the carrier style says it once', async () => {
    const container = await AstroContainer.create()
    const fit = { id: 1, name: 'Thanatos', full_name: 'Thanatos', ship_id: 23911, areas: ['capitals'], size: 'capital', style: 'Carrier', ship_type: 'Carrier', new_player: false, search: 'thanatos carrier' }
    const line = async (style: string) => {
        const html = await container.renderToString(FittingBrowseCard as any, { props: { fit: { ...fit, style } } })
        return html.match(/<p[^>]*>([\s\S]*?)<\/p>/)![1].replace(/<[^>]*>/g, '|').split('|').map((part) => part.trim()).filter(Boolean)
    }
    expect(await line('Carrier')).toEqual(['Carrier'])
    expect(await line('Kite')).toEqual(['Kite', 'carrier'])
    expect(await line('')).toEqual(['Carrier'])
})
