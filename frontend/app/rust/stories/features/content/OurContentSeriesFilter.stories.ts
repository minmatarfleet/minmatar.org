import { expect, within } from 'storybook/test'
import ContentSeriesFilter from '@components/blocks/our_content/ContentSeriesFilter.astro'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Content/OurContentSeriesFilter',
    component: ContentSeriesFilter,
    parameters: {
        docs: {
            description: {
                component: 'Narrows the Videos or Newspapers tab of Our content to one series, picked by its logo. Each option is a link, so a filtered tab has its own address. The series and their logos are `CONTENT_SERIES` in `@helpers/our_content`.',
            },
        },
    },
    argTypes: {
        tab: { control: 'select', options: ['videos', 'newspapers'], description: 'The tab it is on.' },
        series: { control: 'text', description: 'The series picked, by id; null for all of them.' },
    },
    args: { tab: 'videos', series: null },
}

export const Videos = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'All' })).toHaveAttribute('aria-current', 'page')
        await expect(canvas.getByRole('link', { name: 'The COPE' })).toHaveAttribute('href', '/alliance/content/videos/?series=the-cope')
    },
}

export const FrontlinesPicked = {
    args: { tab: 'newspapers', series: 'frontlines' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Frontlines' })).toHaveAttribute('aria-current', 'page')
        await expect(canvas.getByRole('link', { name: 'All' })).not.toHaveAttribute('aria-current')
    },
}
