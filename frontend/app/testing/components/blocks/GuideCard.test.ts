import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import GuideCard from '@components/blocks/GuideCard.astro'
import MarketTiles from '@components/blocks/MarketTiles.astro'
import { guides } from '@/data/guides'

// #3226: the whole guide card is the link, "Read guide →" is the cue, and the
// one action is a small share button, not an Actions menu.
async function render_card(coming_soon = false) {
    const container = await AstroContainer.create()
    const guide = { ...guides.find((entry) => !entry.comingSoon)!, comingSoon: coming_soon }
    return container.renderToString(GuideCard, { props: { guide } })
}

test('a live guide card has the cue and a share button, not an Actions menu', async () => {
    const html = await render_card()
    expect(html).toContain('guide-card__hitbox')
    expect(html).toContain('Read guide →')
    expect(html).toContain('guide-card__share')
    expect(html).toMatch(/aria-label="Copy link: [^"]+"/)
    expect(html).toContain('navigator.clipboard.writeText')
    expect(html).not.toContain('action-menu')
})

test('a coming-soon guide card has no link and no share button', async () => {
    const html = await render_card(true)
    expect(html).toContain('Coming soon')
    expect(html).not.toContain('guide-card__hitbox')
    expect(html).not.toContain('guide-card__share')
})

test('/market shows the five standard tiles, each with its button and no section headings', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(MarketTiles)
    expect(html.match(/class="[^"]*\btile\b/g)?.length).toBe(5)
    for (const href of ['/market/freight/calculator/', '/market/buyback/', '/industry/loyalty/', '/market/ops/', '/market/fitting_orders/']) {
        expect(html).toContain(`href="${href}"`)
    }
    expect(html).not.toContain('Alliance market')
    expect(html).not.toContain('market-tile')
})
