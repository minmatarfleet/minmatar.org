import { expect } from 'storybook/test'
import ContentFeature from '@components/blocks/ContentFeature.astro'

type Ctx = { canvasElement: HTMLElement }

const ITEMS = [
    { kicker: 'Videos', title: 'Year in Review YC128', href: '/alliance/propaganda/year-in-review-275', image: '/images/videos-cover.jpg', post_id: 275 },
    { kicker: 'The Cope', title: 'The Imperium Retreats', href: '/alliance/propaganda/the-cope-276', image: '/images/propaganda-cover.jpg', post_id: 276 },
    { kicker: 'Economic report', title: 'Amamake Market Report · November YC128', href: '/amamake-market/', image: '/images/series-cover.jpg' },
]

const leads = (el: HTMLElement) => Array.from(el.querySelectorAll('.content-feature__lead'))
const rows = (el: HTMLElement) => Array.from(el.querySelectorAll('.content-feature__row'))

export default {
    title: 'Components/Data display/ContentFeature',
    component: ContentFeature,
    parameters: {
        docs: {
            description: {
                component: [
                    'A featured-content column, as the homepage\'s "Latest" draws it and the campaign Overview reuses it: one big lead (image, kicker, title) that rotates through `items` every `seconds` with a fill bar, and the rest as "up next" rows in the order they come round. Hover or focus holds it still; reduced motion stops it.',
                    'Each item is wrapped in a `ContentViewerLink`, so a post (`post_id`) or any page the viewer shows opens in the page\'s `ContentViewer`; a new tab still opens the page. Put one `ContentViewer` on the page. It runs on `landing_rotator`, loaded in the head scripts.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        items: { control: 'object', description: '`ContentFeatureItem[]`: kicker, title, href, image, optional thumb and post_id.' },
        heading: { control: 'text', description: 'The column heading and its accessible name.' },
        link: { control: 'object', description: 'A link at the end of the heading row (`{ href, label }`).' },
        seconds: { control: 'number', description: 'How long each lead stays.' },
    },
    args: { items: ITEMS, heading: 'Latest', link: { href: '#news', label: 'View all news' }, seconds: 7 },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const aside = canvasElement.querySelector('aside.content-feature') as HTMLElement
        await expect(aside).toHaveAttribute('aria-label', 'Latest')
        // Every lead is rendered; only the first is current until the rotator runs.
        await expect(leads(canvasElement)).toHaveLength(3)
        await expect(leads(canvasElement)[0]).toHaveClass('is-current')
        await expect(leads(canvasElement)[1]).not.toHaveClass('is-current')
        // The heading row carries the link.
        await expect(canvasElement.querySelector('.content-feature__header a')).toHaveAttribute('href', '#news')
    },
}

export const OpensInTheViewer = {
    name: 'Posts open in the ContentViewer',
    play: async ({ canvasElement }: Ctx) => {
        const lead = leads(canvasElement)[0] as HTMLAnchorElement
        await expect(lead).toHaveAttribute('href', '/alliance/propaganda/year-in-review-275')
        await expect(lead.getAttribute('hx-get')).toContain('source=post&id=275')
        // The up-next rows link the same way; the current lead's own row is hidden.
        await expect(rows(canvasElement)).toHaveLength(3)
        await expect((rows(canvasElement)[0] as HTMLElement).style.display).toBe('none')
    },
}

export const WithoutLink = {
    name: 'No heading link',
    args: { link: null, heading: 'Campaign news' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelector('.content-feature__header h2')).toHaveTextContent('Campaign news')
        await expect(canvasElement.querySelector('.content-feature__header a')).toBeNull()
    },
}

export const Empty = {
    name: 'Nothing to feature renders nothing',
    args: { items: [] },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelector('aside.content-feature')).toBeNull()
    },
}
