import { expect, within } from 'storybook/test'
import StandingCoalitionOffers from '@components/blocks/affiliations/StandingCoalitionOffers.astro'
import * as fixtures from '../../../fixtures/features/affiliations'

export default {
    title: 'Features/Intel and combat/StandingCoalitionOffers',
    component: StandingCoalitionOffers,
    parameters: {
        docs: {
            description: {
                component: 'In the coalition form, once an alliance is picked: who flies with it, by their share of the same kills, and whose agreement will cover them all. Each button adds to the form around it.',
            },
        },
    },
    argTypes: { options: { control: 'object', description: 'IntelCoalitionOptions; null before anything is picked.' } },
    args: { options: fixtures.coalition_options },
}

type Play = { canvasElement: HTMLElement }

export const WhoFliesWithThem = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Flies with Hearthguard Federation' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add all 3' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Add Tallow Street Team' })).toHaveTextContent('76%')
        await expect(canvas.getByText('Hearthguard Federation\'s agreement will cover all of them.')).toBeVisible()
    },
}

export const TwoAgreementsAndNobodyToOffer = {
    args: { options: { flies_with: 'Hearthguard Federation', offered: [], agreements: ['Hearthguard Federation', 'Lime Kiln'] } },
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('The agreements of Hearthguard Federation and Lime Kiln will cover all of them.')).toBeVisible()
        await expect(canvas.queryByRole('button')).toBeNull()
    },
}
