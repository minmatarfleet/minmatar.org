import { expect, within } from 'storybook/test'
import FittingPrice from '@components/blocks/FittingPrice.astro'
import type { PlayArgs } from './_helpers'
import { fit_supply } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingPrice',
    component: FittingPrice,
    parameters: { docs: { description: { component: 'What a fit costs: the lowest price at each place that sells it whole, with contracts and market orders counted together, and what SRP pays. With none for sale it says how many of its parts are on the market. From `GET /api/fittings/{id}/supply`.' } } },
    argTypes: {
        supply: { control: 'object', description: 'The places (`FittingSupplyPlace[]`), home first.' },
        srp_amount: { control: 'number', description: 'What SRP pays; 0 hides it.' },
    },
    args: { supply: fit_supply, srp_amount: 35_000_000 },
}

export const ForSale = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('29.4M ISK')).toBeVisible()
        await expect(view.getByText('36 in Amamake')).toBeVisible()
        await expect(view.queryByText(/Forward base/)).toBeNull()
        await expect(view.getByText('35M ISK')).toBeVisible()
    },
}

export const NoneForSale = {
    args: { supply: [fit_supply[1]], srp_amount: 0 },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('None for sale')).toBeVisible()
        await expect(view.getByText('2 of 14 parts')).toBeVisible()
        await expect(view.queryByText('SRP')).toBeNull()
    },
}
