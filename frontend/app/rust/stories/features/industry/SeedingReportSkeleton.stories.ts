import { expect, within } from 'storybook/test'
import SeedingReportSkeleton from '@components/blocks/market_seeding/SeedingReportSkeleton.astro'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/SeedingReportSkeleton',
    component: SeedingReportSkeleton,
    parameters: {
        docs: {
            description: {
                component: 'The loading state of the Market Report tab (`/market/ops/report/`): the boxes, headings and rows of SeedingReport, so nothing jumps when the numbers arrive.',
            },
        },
    },
    argTypes: {
        monthly: { control: 'boolean', description: 'Keep room for the monthly reports: they are about Amamake.' },
    },
    args: { monthly: true },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvasElement.querySelector('[aria-busy="true"]')).toHaveTextContent('Loading')
        await expect(canvas.getByText('Top items sold')).toBeVisible()
        // Every type the report can list, Other included, and the top 8 items.
        await expect(canvasElement.querySelectorAll('.report-skeleton__row:not(.report-skeleton__row--icon)')).toHaveLength(9)
        await expect(canvasElement.querySelectorAll('.report-skeleton__row--icon')).toHaveLength(8)
        await expect(canvas.getByText('Monthly reports')).toBeVisible()
    },
}

export const NoMonthlyReports = {
    args: { monthly: false },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByText('Monthly reports')).toBeNull()
    },
}
