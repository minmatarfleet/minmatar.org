import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'
import EmptyState from '@components/blocks/EmptyState.astro'

const PICTURE = '<img src="/images/sneak-grass.png" alt="" width="224" height="224" />'

describe('EmptyState picture slot', () => {
    test('puts the picture beside the prominent message', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(EmptyState, {
            props: { title: 'No fleets scheduled.', hint: 'Sneak’s touching grass.' },
            slots: { picture: PICTURE, action: '<a href="/fleets/history/">See past fleets</a>' },
        })
        const doc = new DOMParser().parseFromString(html, 'text/html')
        const pictured = doc.querySelector('.empty-state-pictured')
        expect(pictured).not.toBeNull()
        expect(pictured!.querySelector('.empty-state__picture img')?.getAttribute('src')).toBe('/images/sneak-grass.png')
        expect(pictured!.querySelector('.empty-state--prominent .empty-state__title')?.textContent).toBe('No fleets scheduled.')
        expect(pictured!.querySelector('.empty-state__hint')?.textContent).toBe('Sneak’s touching grass.')
        expect(pictured!.querySelector('a[href="/fleets/history/"]')).not.toBeNull()
    })

    test('without a picture keeps the plain markup', async () => {
        const container = await AstroContainer.create()
        const html = await container.renderToString(EmptyState, { props: { title: 'No doctrines yet', hint: 'Add one.' } })
        expect(html).not.toContain('empty-state-pictured')
        expect(html).not.toContain('empty-state__picture')
        expect(html).toContain('empty-state--prominent')
    })
})
