import { expect, within } from 'storybook/test'
import ContentReports from '@components/blocks/our_content/ContentReports.astro'

export default {
    title: 'Features/Content/OurContentReports',
    component: ContentReports,
    parameters: {
        docs: {
            description: {
                component: 'The Reports tab of [Our content](/alliance/content/reports/): our campaigns, then every monthly report in one table, a row a month and a column a kind. It reads `src/data` itself (`@helpers/content_reports`), so a new report or newsletter appears by itself. On phones each month is a list that names the kind.',
            },
        },
    },
    argTypes: {},
    args: {},
}

export const Default = {
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'November' })).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Minmatar took three systems. Amamake cost 3.9 trillion.' })).toHaveAttribute('href', '/warzone/yc128-11/')
    },
}

export const OnAPhone = {
    name: 'On a phone, each month is a list',
    globals: { viewport: { value: 'mobile1' } },
    play: async ({ canvasElement }: { canvasElement: HTMLElement }) => {
        // Each report names its kind itself, for phones and for screen readers.
        await expect(within(canvasElement).getAllByText('Amamake market').length).toBeGreaterThan(1)
    },
}
