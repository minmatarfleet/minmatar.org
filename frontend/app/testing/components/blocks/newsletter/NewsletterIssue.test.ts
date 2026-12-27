import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, it } from 'vitest'

import NewsletterIssue from '@components/blocks/newsletter/NewsletterIssue.astro'
import { YC128_12 } from '@/data/newsletter/yc128-12'
import type { NewsletterFeatureSection, NewsletterFeaturesSection, NewsletterFigure, NewsletterIssue as Issue, NewsletterRolesSection, NewsletterRollupSection } from '@/data/newsletter/types'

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
        const blocks = [...html.matchAll(/class="\[ nl-changelog__group \]"[^>]*>([\s\S]*?)<\/div>/g)].map((match) => match[1].replace(/<[^>]+>/g, ''))
        expect(blocks).toHaveLength(2)
        expect(blocks[0]).toContain('New tribe: Combat')
        expect(blocks[0]).toContain('Dreads → Combat')
        expect(blocks[1]).toContain('Fanfest → Pulse')
    })
})

const rollup_section = (overrides: Partial<NewsletterRollupSection> = {}): NewsletterRollupSection => ({
    kind: 'rollup',
    id: 'fleets',
    toc_label: 'Fleets',
    kicker: 'On grid',
    title: 'December so far',
    stats: [],
    nights_title: 'Biggest nights',
    nights: [],
    fcs_title: 'The FCs who took us out',
    ...overrides,
})

const fc = (character_id: number, character_name: string) => ({ character_id, character_name, fleets: 1, first_fleets: false })

const group_titles = (html: string): string[] => [...html.matchAll(/class="\[ nl-fc-group__title \]"[^>]*>([^<]*)</g)].map((match) => match[1])

describe('NewsletterIssue FC list', () => {
    it('lists the FCs under one heading per kind of fleet', async () => {
        const section = rollup_section({
            fc_groups: [
                { title: 'Strategic fleets', fcs: [fc(1, 'Alpha FC')] },
                { title: 'Supply fleets', fcs: [fc(2, 'Bravo FC')] },
            ],
        })
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [section] })
        expect(group_titles(html)).toEqual(['Strategic fleets', 'Supply fleets'])
        expect(html.indexOf('Alpha FC')).toBeLessThan(html.indexOf('Supply fleets'))
        expect(html.indexOf('Bravo FC')).toBeGreaterThan(html.indexOf('Supply fleets'))
    })

    it('leaves out a kind of fleet nobody led', async () => {
        const section = rollup_section({
            fc_groups: [
                { title: 'Strategic fleets', fcs: [fc(1, 'Alpha FC')] },
                { title: 'Supply fleets', fcs: [] },
            ],
        })
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [section] })
        expect(group_titles(html)).toEqual(['Strategic fleets'])
    })

    it('keeps a plain FC list without headings', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [rollup_section({ fcs: [fc(1, 'Alpha FC')] })] })
        expect(group_titles(html)).toEqual([])
        expect(html).toContain('Alpha FC')
    })
})

describe('NewsletterIssue features section', () => {
    const features: NewsletterFeaturesSection = {
        kind: 'features',
        id: 'features',
        toc_label: 'Features',
        kicker: 'Features',
        title: 'New on the site',
        blocks: [
            { kicker: 'Fleets', title: 'Voice', items: [{ title: 'Sign in', text: 'No password.' }], cta: { links: [{ label: 'Set up voice', href: '/voice/' }] } },
            { kicker: 'Also new', title: 'Small things', items: [{ title: 'Tasks', text: 'One list.' }, { title: 'Mentors', text: 'Book a class.' }] },
        ],
    }

    it('keeps every feature inside one section, one panel each with its own heading', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [features] })
        expect(html.match(/<section /g)).toHaveLength(1)
        expect(html.match(/class="\[ nl-panel nl-feature-block \]"/g)).toHaveLength(2)
        expect([...html.matchAll(/<h3 class="\[ nl-h3 \]"[^>]*>([^<]*)</g)].map((match) => match[1])).toEqual(['Voice', 'Small things'])
        expect(html).toContain('href="/voice/"')
    })

    it('lists the features in the table of contents once, as one entry', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [features] })
        expect(html.match(/href="#features"/g)).toHaveLength(1)
        expect(html).not.toContain('href="#voice"')
    })
})

describe('NewsletterIssue video figure', () => {
    const story = (figure_overrides: Partial<NewsletterFigure> = {}): NewsletterFeatureSection => ({
        kind: 'feature',
        id: 'war',
        layout: 'story',
        toc_label: 'War',
        kicker: 'Campaigns',
        title: 'Second Providence War',
        figures: [{ src: '/images/x.webp', width: 1016, height: 536, alt: 'Battleships', caption: 'The cinematic.', wide: true, ...figure_overrides }],
    })

    it('plays a figure with a post in the content viewer, from a link to the post', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [story({ post: { post_id: 279, slug: 'war-declared', title: 'War declared' } })] })
        const link = html.match(/<a [^>]*class="\[ content-viewer-link \][^"]*nl-shot__video[^"]*"[^>]*>[\s\S]*?<\/a>/)?.[0] ?? ''
        expect(link).toContain('href="/alliance/propaganda/war-declared-279"')
        expect(link).toContain('source=post')
        expect(link).toContain('id=279')
        expect(link).toContain('aria-label="Play War declared"')
        expect(link).toContain('src="/images/x.webp"')
        expect(link).toContain('nl-watch__play')
    })

    it('keeps a figure without a post a plain image', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [story()] })
        expect(html).toContain('src="/images/x.webp"')
        expect(html).not.toContain('content-viewer-link')
        expect(html).not.toContain('nl-watch__play')
    })
})

describe('NewsletterIssue feature cards and links', () => {
    const section = (blocks: NewsletterFeaturesSection['blocks']): NewsletterFeaturesSection => ({
        kind: 'features', id: 'features', toc_label: 'Features', kicker: 'Features', title: 'New on the site', blocks,
    })

    it('shows a block with text and no items as a card: the text and its buttons, no list', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [section([
            { kicker: 'Fleets', title: 'Mumble', text: 'Voice is on Mumble.', cta: { links: [{ label: 'Set up voice', href: '/voice/' }, { label: 'Read the guide', href: '/learning/guides/mumble-guide/', secondary: true }] } },
        ])] })
        expect(html).toMatch(/class="\[ nl-feature-block__text \]"[^>]*>Voice is on Mumble\.<\/p>/)
        expect(html).not.toContain('nl-hits')
        expect(html).toContain('href="/voice/"')
        expect(html).toContain('href="/learning/guides/mumble-guide/"')
    })

    it('links an item with a page to it with Check it out, and leaves the others plain', async () => {
        const html = await render({ ...YC128_12, lead_video: undefined, sections: [section([
            { kicker: 'Also new', title: 'Small things', items: [{ title: 'Tasks', text: 'One list.', href: '/tasks/' }, { title: 'Faster', text: 'Quicker pages.' }] },
        ])] })
        const links = [...html.matchAll(/<a class="\[ nl-hits__link \]"[^>]*href="([^"]*)"[^>]*>Check it out<\/a>/g)].map((match) => match[1])
        expect(links).toEqual(['/tasks/'])
    })
})
