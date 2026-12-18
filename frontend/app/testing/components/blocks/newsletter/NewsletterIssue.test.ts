import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it } from 'vitest'

import NewsletterIssue from '@components/blocks/newsletter/NewsletterIssue.astro'
import { YC128_12 } from '@/data/newsletter/yc128-12'
import type { NewsletterIssue as Issue, NewsletterRolesSection } from '@/data/newsletter/types'

const roles_section = (overrides: Partial<NewsletterRolesSection> = {}): NewsletterRolesSection => ({
    kind: 'roles',
    id: 'tribes',
    toc_label: 'Tribes',
    kicker: 'Tribes',
    title: 'Tribe shuffling',
    lede: 'We regrouped the tribes.',
    changes: [
        { title: 'New tribe: Combat', items: ['Dreads → Combat', 'Carriers → Combat'] },
        { title: 'Pulse', items: ['Fanfest → Pulse'] },
    ],
    seats_title: 'Help wanted',
    seats_lede: 'These tribes are looking for chiefs!',
    tribes: [
        {
            name: 'Combat',
            groups: [
                { group: 'Carriers', href: '/alliance/tribes/7/2/members/', seats: ['USTZ', 'EUTZ'] },
                { group: 'Fishermen', href: '/alliance/tribes/7/19/members/', seats: ['USTZ'] },
            ],
        },
    ],
    ...overrides,
})

const issue_with = (section: NewsletterRolesSection): Issue => ({ ...YC128_12, lead_video: undefined, sections: [section] })

async function render(issue: Issue): Promise<string> {
    const container = await AstroContainer.create()
    return container.renderToString(NewsletterIssue, { props: { issue }, request: new Request('http://localhost/newsletter/yc128-12/') })
}

const cards = (html: string): string[] => [...html.matchAll(/class="\[ nl-seat-card \]"[^>]*>([\s\S]*?)<\/a>/g)].map((match) => match[1])

describe('NewsletterIssue tribes section', () => {
    it('shows a card only for groups with both chief seats open', async () => {
        const html = await render(issue_with(roles_section()))
        const shown = cards(html)
        expect(shown).toHaveLength(1)
        expect(shown[0]).toContain('Carriers')
        expect(shown[0]).toContain('Combat')
        expect(html).not.toContain('Fishermen')
        expect(html).toContain('href="/alliance/tribes/7/2/members/"')
    })

    it('leaves the cards out when no group has both seats open', async () => {
        const section = roles_section({ tribes: [{ name: 'Pulse', groups: [{ group: 'Fanfest', href: '/alliance/tribes/4/20/members/', seats: ['EUTZ'] }] }] })
        const html = await render(issue_with(section))
        expect(html).not.toContain('nl-seat-cards')
        expect(html).toContain('Help wanted')
    })

    it('renders the changelog as one block per tribe', async () => {
        const html = await render(issue_with(roles_section()))
        const blocks = [...html.matchAll(/class="\[ nl-changelog__group \]"[^>]*>([\s\S]*?)<\/div>/g)].map((match) => match[1])
        expect(blocks).toHaveLength(2)
        expect(blocks[0]).toContain('New tribe: Combat')
        expect(blocks[0]).toContain('Dreads → Combat')
        expect(blocks[1]).toContain('Fanfest → Pulse')
    })
})
