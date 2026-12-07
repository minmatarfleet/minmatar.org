import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import type { LandingEvent } from '@dtypes/api.minmatar.org'
import LandingLine from '@components/blocks/landing/LandingLine.astro'

const event: LandingEvent = {
    action: 'killed',
    character_id: 90000001,
    character_name: 'Some Pilot',
    kind: 'kill',
    occurred_at: '2026-12-06T14:07:00Z',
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
}

const render = async (props: Record<string, unknown>) => {
    const container = await AstroContainer.create()
    return container.renderToString(LandingLine, { props: { event, ...props }, request: new Request('http://localhost/') })
}

describe('LandingLine', () => {
    test('long lists (the week table) keep lazy portraits and icons by default', async () => {
        const html = await render({})
        const images = html.match(/<img[^>]*>/g) ?? []
        expect(images).toHaveLength(2)
        for (const image of images)
            expect(image).toContain('loading="lazy"')
    })

    test('loading eager loads the portrait and icon eagerly', async () => {
        const html = await render({ loading: 'eager' })
        const images = html.match(/<img[^>]*>/g) ?? []
        expect(images).toHaveLength(2)
        for (const image of images)
            expect(image).toContain('loading="eager"')
    })
})
