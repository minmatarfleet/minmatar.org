import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import GuideCard from '@components/blocks/GuideCard.astro'
import { guides } from '@/data/guides'

// #3226: the whole guide card is the link, "Read guide →" is the cue, and it has
// no buttons: a guide is shared from its own title (#3979).
async function render_card(coming_soon = false, more = {}) {
    const container = await AstroContainer.create()
    const guide = { ...guides.find((entry) => !entry.comingSoon)!, comingSoon: coming_soon, ...more }
    return container.renderToString(GuideCard, { props: { guide } })
}

test('a live guide card is one link with the cue and no buttons', async () => {
    const html = await render_card()
    expect(html).toContain('guide-card__hitbox')
    expect(html).toContain('Read guide →')
    expect(html).not.toContain('<button')
})

test('only an overview guide takes the wide card', async () => {
    expect(await render_card(false, { full_row: true })).toMatch(/<article[^>]*guide-card--full-row/)
    expect(await render_card(false, { full_row: undefined })).not.toMatch(/<article[^>]*guide-card--full-row/)
})

test('a coming-soon guide card has no link', async () => {
    const html = await render_card(true)
    expect(html).toContain('Coming soon')
    expect(html).not.toContain('guide-card__hitbox')
    expect(html).not.toContain('<button')
})
