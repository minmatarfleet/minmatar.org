import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import type { LandingEvent } from '@dtypes/api.minmatar.org'
import LandingLive from '@components/blocks/landing/LandingLive.astro'

const event = (character_name: string, minute: number): LandingEvent => ({
    action: 'killed',
    character_id: 90000001,
    character_name,
    kind: 'kill',
    occurred_at: `2026-12-06T14:${String(minute).padStart(2, '0')}:00Z`,
    others: 0,
    region: 'The Bleak Lands',
    verb: 'killed',
    subject: 'Algos',
    subject_type: 'type',
    subject_id: 32872,
    tail: '',
    detail: '',
    amount: 0,
    on_alt: false,
    undisclosed: false,
})

const render = async (events: LandingEvent[]) => {
    const container = await AstroContainer.create()
    return container.renderToString(LandingLive, { props: { events }, request: new Request('http://localhost/') })
}

describe('LandingLive', () => {
    test('is one quiet line: the newest event shows without JavaScript, the rest wait hidden', async () => {
        const html = await render([event('Newest Pilot', 7), event('Older Pilot', 5)])
        // Each line from its opening tag up to the next line.
        const lines = html.split(/(?=<span class="\[ landing-live__line \]")/).slice(1)
        expect(lines).toHaveLength(2)
        const visible = lines.filter((line) => !/^<span[^>]*display: none/.test(line))
        expect(visible).toHaveLength(1)
        expect(visible[0]).toContain('Newest Pilot')
        expect(visible[0]).not.toContain('Older Pilot')
        expect(html).toContain('Live')
        expect(html).toContain('The Bleak Lands · <time')
    })

    test('playback starts on the newest line: hydration keeps it showing', async () => {
        const html = await render([event('Newest Pilot', 7), event('Older Pilot', 5)])
        expect(html).toContain('head: 0,')
        expect(html).toContain('x-show="head === 0"')
        expect(html.indexOf('Newest Pilot')).toBeLessThan(html.indexOf('Older Pilot'))
        expect(html).not.toContain('this.head = 0')
    })

    test('has no view-more link (the hero peeks into Featured instead)', async () => {
        const html = await render([event('Newest Pilot', 7)])
        expect(html).not.toContain('landing-live__all')
        expect(html).not.toContain('View more activity')
    })

    test('hidden lines load their portrait and ship icon eagerly, so a line never appears with an empty square', async () => {
        const html = await render([event('Newest Pilot', 7), event('Older Pilot', 5)])
        const images = html.match(/<img[^>]*>/g) ?? []
        // Two lines, each with a portrait and a ship icon.
        expect(images).toHaveLength(4)
        for (const image of images) {
            expect(image).toContain('loading="eager"')
            expect(image).not.toContain('loading="lazy"')
        }
    })

    test('renders nothing without events', async () => {
        const html = await render([])
        expect(html).not.toContain('landing-live')
    })
})
