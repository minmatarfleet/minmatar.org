import { expect } from 'storybook/test'
import ContentNewsGrid from '@components/blocks/ContentNewsGrid.astro'
import { eve_day_short } from '@helpers/date'

type Ctx = { canvasElement: HTMLElement }

const post = (post_id: number, title: string, tag: string, image?: string) => ({
    post_id,
    title,
    state: 'published',
    slug: title.toLowerCase().replace(/[^a-z0-9]+/g, '-'),
    date_posted: '2026-11-18T12:00:00Z',
    user_id: 1,
    author: { character_id: 0, character_name: 'Minmatar Fleet' },
    tags: [tag],
    ...(image ? { image } : {}),
})

const POSTS = [
    post(277, 'Metropolis Daily News #277', 'Metropolis', '/images/propaganda-cover.jpg'),
    post(276, 'The Cope: The Imperium Retreats', 'The Cope', 'https://i.ytimg.com/vi/abc123/maxresdefault.jpg'),
    post(275, 'Rust and Blood: Holding Amamake', 'Rust and Blood'),
]

const cards = (el: HTMLElement) => Array.from(el.querySelectorAll('.content-news li'))

export default {
    title: 'Components/Data display/ContentNewsGrid',
    component: ContentNewsGrid,
    parameters: {
        docs: {
            description: {
                component: [
                    'A grid of post cards, as the homepage\'s news section draws it and the campaign Overview reuses it: a 16:10 thumbnail, the post\'s first tag as a kicker, the title and the date.',
                    'Each card is a `ContentViewerLink`, so a click opens the post in the page\'s `ContentViewer` and a new tab opens the full page. A post with no image shows `fallback_image`; YouTube covers use the smaller hqdefault thumbnail.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        posts: { control: 'object', description: '`PostListUI[]` to show, in order.' },
        fallback_image: { control: 'text', description: 'The image for a post without one.' },
    },
    args: { posts: POSTS, fallback_image: '/images/series-cover.jpg' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(cards(canvasElement)).toHaveLength(3)
        await expect(canvasElement.querySelector('.content-news__title')).toHaveTextContent('Metropolis Daily News #277')
        await expect(canvasElement.querySelector('.content-news__kicker')).toHaveTextContent('Metropolis')
        await expect(canvasElement.querySelector('.content-news__date')).toHaveTextContent(eve_day_short('en', '2026-11-18'))
    },
}

export const Thumbnails = {
    name: 'Fallback image and YouTube thumbnails',
    play: async ({ canvasElement }: Ctx) => {
        const images = Array.from(canvasElement.querySelectorAll('.content-news img')) as HTMLImageElement[]
        await expect(images[1].getAttribute('src')).toContain('hqdefault.jpg')
        await expect(images[2].getAttribute('src')).toBe('/images/series-cover.jpg')
    },
}

export const OpensInTheViewer = {
    name: 'Cards open in the ContentViewer',
    play: async ({ canvasElement }: Ctx) => {
        const link = canvasElement.querySelector('.content-news a') as HTMLAnchorElement
        await expect(link.getAttribute('hx-get')).toContain('source=post&id=277')
    },
}

export const Empty = {
    name: 'No posts renders nothing',
    args: { posts: [] },
    parameters: { rust: { allow_empty: true } },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelector('.content-news')).toBeNull()
    },
}
