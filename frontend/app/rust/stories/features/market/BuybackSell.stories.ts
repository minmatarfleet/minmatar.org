import { expect, userEvent, within } from 'storybook/test'
import BuybackSell from '@components/blocks/buyback/BuybackSell.astro'
import { long_offer, nothing_bought, offer, settings } from '../../../fixtures/features/buyback-sell'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/BuybackSell',
    component: BuybackSell,
    parameters: {
        docs: {
            description: {
                component: 'The Sell tab of Buyback: the paste box beside our rates and stations, and what we buy. A paste swaps the tab for its answer: the offer and the contract\'s fields stay in view beside the items. Under 890px the rates come first and the paste box is in a drawer that the page\'s bottom bar opens.',
            },
        },
    },
    argTypes: {
        settings: { control: 'object', description: 'What we buy, the rates and the stations, from the buyback settings.' },
        paste: { control: 'text', description: 'The pasted text, kept in the box.' },
        appraisal: { control: 'object', description: 'The answer to the paste. Without one, the rates show.' },
    },
    args: { settings, paste: '', appraisal: null },
}

export const Rates = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('95%')).toBeVisible()
        await expect(canvas.getByText('90%')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: /Bacteria/ })).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: /Veldspar/ }))
        await expect(canvas.getAllByText('Maelstrom')[0]).toBeVisible()
        await expect(canvas.getByRole('button', { name: '2 more' })).toBeVisible()
    },
}

export const Offer = {
    args: { paste: 'Bacteria\t12000\nNanites\t3200\nTritanium\t250000\nCompresed Scordite\t12', appraisal: offer },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('35,800,000')).toBeVisible()
        await expect(canvas.getByRole('region', { name: 'Leave out of the contract' })).toHaveTextContent('Tritanium')
        await expect(canvas.getAllByRole('row')[1]).toHaveTextContent('Nanites')
    },
}

export const NothingBought = {
    args: { paste: 'Tritanium\t250000', appraisal: nothing_bought },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('region', { name: /buy these/ })).toHaveTextContent('Tritanium')
        await expect(canvas.queryByRole('button', { name: 'Copy price' })).toBeNull()
    },
}

export const LongOffer = {
    args: { paste: 'Nanites\t12000000', appraisal: long_offer },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getAllByText('114,000,000,000')[0]).toBeVisible()
    },
}
