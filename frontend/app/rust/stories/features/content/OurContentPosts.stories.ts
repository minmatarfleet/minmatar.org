import { expect, within } from 'storybook/test'
import ContentPosts from '@components/blocks/our_content/ContentPosts.astro'
import { content_cards } from '@helpers/our_content'
import { posts_our_content } from '../../../fixtures/features/content'

type Ctx = { canvasElement: HTMLElement }
const cards = content_cards(posts_our_content)

export default {
    title: 'Features/Content/OurContentPosts',
    component: ContentPosts,
    parameters: {
        docs: {
            description: {
                component: [
                    'What a tab of [Our content](/alliance/content/) shows. Latest leads with the newest video beside the newest poster, then three dispatches, a wall of posters and papers, the newest reports and the two banners. Videos and Dispatches are a grid whose first card fills the width on phones; Posters are a wall of whole pictures; Newspapers and Comics are pages in rows of five (two on phones).',
                    '`content_cards()` in `@helpers/our_content` sorts posts into tabs and series, drops copies and writes the titles; pass its cards. The list is a `data-viewer-list`, so the arrows of the page\'s ContentViewer go through it.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        tab: { control: 'select', options: ['latest', 'videos', 'posters', 'dispatches', 'newspapers', 'comics'], description: 'Which tab (Reports is ContentReports).' },
        series: { control: 'text', description: 'Only this series, by id (`the-cope`, `frontlines`).' },
        cards: { control: 'object', description: 'Every card, from `content_cards(posts)`.' },
    },
    args: { tab: 'latest', series: null, cards },
}

export const Latest = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'The Imperium retreats' })).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'Frontline report' })).toBeVisible()
    },
}

export const Videos = {
    args: { tab: 'videos' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('a.content-viewer-link').length).toBe(2)
    },
}

export const Posters = {
    args: { tab: 'posters' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'YC128' })).toBeVisible()
        await expect(within(canvasElement).getByRole('heading', { name: 'YC127' })).toBeVisible()
    },
}

export const OnlyFrontlines = {
    name: 'Newspapers, only Frontlines',
    args: { tab: 'newspapers', series: 'frontlines' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('a.content-viewer-link').length).toBe(1)
    },
}

export const Comics = {
    args: { tab: 'comics' },
    play: async ({ canvasElement }: Ctx) => {
        const titles = [...canvasElement.querySelectorAll('a.content-viewer-link')].map((link) => link.textContent?.trim())
        await expect(titles).toEqual(['1. Invasion', '2. Lowsec strikes back'])
    },
}

export const Empty = {
    args: { tab: 'dispatches', cards: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(canvasElement.querySelectorAll('a.content-viewer-link').length).toBe(0)
        await expect(canvasElement.textContent?.trim()).not.toBe('')
    },
}
