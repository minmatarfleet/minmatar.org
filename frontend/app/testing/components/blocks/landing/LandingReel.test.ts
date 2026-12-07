import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import LandingReel from '@components/blocks/landing/LandingReel.astro'
import type { LandingReelItem } from '@components/blocks/landing/LandingReel.astro'

const item = (title: string, extra: Partial<LandingReelItem> = {}): LandingReelItem => ({
    kicker: 'Warzone',
    occurred_at: '2026-12-01T12:00:00Z',
    title,
    image: '/images/propaganda-cover.jpg',
    ...extra,
})

const render = async (items: LandingReelItem[]) => {
    const container = await AstroContainer.create()
    return container.renderToString(LandingReel, { props: { items }, request: new Request('http://localhost/') })
}

describe('LandingReel', () => {
    test('counts the moments as "1 of N", with no eyebrow', async () => {
        const html = await render([item('Amamake held'), item('Record turnout'), item('Huola flipped')])
        expect(html).toMatch(/<strong[^>]*>1<\/strong> of 3/)
        expect(html).not.toContain('landing-reel__eyebrow')
        expect(html).toContain('This month in the warzone')
    })

    test('slides carry the scanline texture and a post reads as a story', async () => {
        const html = await render([item('A post', { href: '/posts/a-post-1/', post_id: 1 })])
        expect(html).toMatch(/class="[^"]*landing-reel__slide crt"/)
        expect(html).toContain('Read the story')
    })

    test('the arrows are the library Button and the first thumb starts current', async () => {
        const html = await render([item('Amamake held'), item('Record turnout')])
        const arrows = (html.match(/<button[^>]*>/g) ?? []).filter((tag) => /aria-label="(Newer|Older)"/.test(tag))
        expect(arrows).toHaveLength(2)
        for (const arrow of arrows) expect(arrow).toMatch(/class="\[ button \] narrow outline"/)
        expect(html).not.toContain('landing-reel__arrow')
        expect(html).toMatch(/class="[^"]*landing-reel__thumb[^"]*is-current/)
    })

    test('renders nothing without moments', async () => {
        const html = await render([])
        expect(html).not.toContain('landing-reel')
    })
})
