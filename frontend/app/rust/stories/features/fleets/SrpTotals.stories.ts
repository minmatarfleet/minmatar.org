import { expect, userEvent, waitFor, within } from 'storybook/test'
import SrpTotals from '@components/blocks/SrpTotals.astro'
import { my_totals, no_average, no_claims } from '../../../fixtures/features/srp_overview'

export default {
    title: 'Features/Fleets/SrpTotals',
    component: SrpTotals,
    parameters: {
        docs: {
            description: {
                component: 'The top of Your losses: what SRP paid the pilot, their approved and rejected claims, and how that compares with the average pilot who uses SRP, for 90 days or all time.',
            },
        },
    },
    argTypes: {
        totals: { control: 'object', description: 'The pilot\'s totals for both periods (SrpMyTotals).' },
    },
    args: { totals: my_totals },
}

type Play = { canvasElement: HTMLElement }

export const BesideTheAverage = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('claims approved, 1 rejected', { selector: ':not([style*="none"]) > p > span' })).toBeVisible()
        await expect(canvas.getByText('60%')).toBeVisible()
        await userEvent.click(canvas.getByRole('radio', { name: 'All time' }))
        await waitFor(() => expect(canvas.getByText('85%')).toBeVisible())
        await waitFor(() => expect(canvas.getByText('60%')).not.toBeVisible())
    },
}

export const NoClaims = {
    args: { totals: no_claims },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('What pilots who use SRP get')[0]).toBeVisible()
        await expect(canvas.queryByText(/claimed more than/)).toBeNull()
    },
}

export const TooFewPilots = {
    args: { totals: no_average },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByText('claim approved')[0]).toBeVisible()
        await expect(canvas.queryByText('Average')).toBeNull()
    },
}
