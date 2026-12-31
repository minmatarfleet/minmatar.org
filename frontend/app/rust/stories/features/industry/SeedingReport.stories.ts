import { expect, within } from 'storybook/test'
import SeedingReport from '@components/blocks/market_seeding/SeedingReport.astro'
import { seeding_report } from '../../../fixtures/features/market'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Industry/SeedingReport',
    component: SeedingReport,
    parameters: {
        docs: {
            description: {
                component: 'The Market Report tab of Market seeding (`/market/ops/report/`): what sold in 30 days, by day, type and item, then the monthly reports. A day with missing data is hatched.',
            },
        },
    },
    argTypes: {
        report: { control: 'object', description: 'The answer of `/api/market/seeding/report`.' },
        monthly: { control: 'boolean', description: 'List the monthly reports: they are about Amamake.' },
    },
    args: { report: seeding_report, monthly: true },
}

export const Default = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('1.33T ISK')).toBeVisible()
        await expect(canvas.getByText('Part of the day is missing')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Large Skill Injector' })).toHaveAttribute('href', '/market/ops/?view=advanced&item=40520')
        await expect(canvas.getByRole('heading', { name: 'Monthly reports' })).toBeVisible()
    },
}

export const NoGaps = {
    args: { report: { ...seeding_report, days: seeding_report.days.map((day) => ({ ...day, missing_data: false })) }, monthly: false },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByText('Part of the day is missing')).toBeNull()
    },
}
