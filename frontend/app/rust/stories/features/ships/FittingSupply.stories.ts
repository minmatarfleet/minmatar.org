import { expect, within } from 'storybook/test'
import FittingSupply from '@components/blocks/FittingSupply.astro'
import type { PlayArgs } from './_helpers'
import { fit_supply } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingSupply',
    component: FittingSupply,
    parameters: { docs: { description: { component: 'Where a fit is for sale on contract and from how much, then what SRP pays. From `GET /api/fittings/{id}/supply`.' } } },
    argTypes: {
        supply: { control: 'object', description: 'The places (`FittingSupplyPlace[]`), home first.' },
        srp_amount: { control: 'number', description: 'What SRP pays; 0 hides the row.' },
    },
    args: { supply: fit_supply, srp_amount: 40_000_000 },
}

export const ForSale = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText('22 for sale')).toBeVisible()
        await expect(view.getByText('from 33M ISK')).toBeVisible()
        await expect(view.getByText('None for sale')).toBeVisible()
        await expect(view.getByText('40M ISK')).toBeVisible()
        await expect(view.getByRole('link', { name: 'Contracts' })).toBeVisible()
    },
}

export const NoneForSale = {
    args: { supply: [fit_supply[1]], srp_amount: 0 },
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.queryByRole('link', { name: 'Contracts' })).toBeNull()
        await expect(view.queryByText('SRP')).toBeNull()
    },
}
