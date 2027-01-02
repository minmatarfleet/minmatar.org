import { expect, within } from 'storybook/test'
import FittingPurchase from '@components/blocks/FittingPurchase.astro'
import type { PlayArgs } from './_helpers'
import { fit_supply, fit_supply_public } from '../../../fixtures/features/ships'

export default {
    title: 'Features/Ships/FittingPurchase',
    component: FittingPurchase,
    parameters: { docs: { description: { component: 'The Purchase tab of an opened fit: how many are for sale at the home staging and in each deployment, on contract and as complete ships’ worth of parts on the market, with the lowest price. The contracts column is there only for who may see contracts. From `GET /api/fittings/{id}/supply`.' } } },
    argTypes: {
        places: { control: 'object', description: 'The places (`FittingSupplyPlace[]`), home first, or null when they couldn’t be read.' },
    },
    args: { places: fit_supply },
}

const rows = (canvas: HTMLElement) => [...canvas.querySelectorAll('.data-grid-row:not(.data-grid-head)')].map((row) => [...row.children].map((cell) => [...cell.children].map((part) => part.textContent?.trim()).join(' ')))

export const TwoPlaces = {
    name: 'Home and a deployment',
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(rows(canvasElement)).toEqual([
            ['Amamake Staging', '22 from 270M', '7 from 286M'],
            ['Forward base Deployment', '54 from 265M', '0'],
        ])
    },
}

export const NoContracts = {
    name: 'A viewer who can’t see contracts',
    args: { places: fit_supply_public },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).queryByText('On contract')).toBeNull()
        await expect(rows(canvasElement)).toEqual([['Amamake Staging', '7 from 286M']])
    },
}

export const Untracked = {
    name: 'A market we don’t track',
    args: { places: [{ ...fit_supply[0], market: null }] },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(rows(canvasElement)).toEqual([['Amamake Staging', '22 from 270M', 'Not tracked']])
    },
}

export const Failed = {
    args: { places: null },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByText('Couldn’t load what’s for sale')).toBeVisible()
    },
}
