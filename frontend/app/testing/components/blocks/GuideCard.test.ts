import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import GuideCard from '@components/blocks/GuideCard.astro'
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
