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
        const lines: string[] = html.match(/class="\[ landing-live__line \]"[^>]*>/g) ?? []
        expect(lines).toHaveLength(2)
        expect(lines.filter((line) => line.includes('display: none'))).toHaveLength(1)
        expect(html).toContain('Live')
        expect(html).toContain('The Bleak Lands · <time')
        expect(html.indexOf('Older Pilot')).toBeLessThan(html.indexOf('Newest Pilot'))
    })

    test('has no view-more link (the hero peeks into Featured instead)', async () => {
        const html = await render([event('Newest Pilot', 7)])
        expect(html).not.toContain('landing-live__all')
        expect(html).not.toContain('View more activity')
    })

    test('renders nothing without events', async () => {
        const html = await render([])
        expect(html).not.toContain('landing-live')
    })
})
