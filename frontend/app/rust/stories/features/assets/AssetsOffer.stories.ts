import { expect, userEvent, within } from 'storybook/test'
import AssetsOffer from '@components/blocks/idle_assets/AssetsOffer.astro'
import { offered_hangar, plain_hangar, ready_hangar, sold_hangar } from '../../../fixtures/features/idle_assets'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Assets/AssetsOffer',
    component: AssetsOffer,
    parameters: {
        docs: { description: { component: 'The Offer column of Assets › Mine: what a freighter pilot pays for the ships in one place, then the contract to make in game.' } },
    },
    args: { hangar: offered_hangar, id: 'assets-offer-0' },
}

export const Default = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        const page = within(canvasElement.ownerDocument.body)
        await expect(canvas.getByText('340M')).toBeInTheDocument()
        await userEvent.click(canvas.getByRole('button', { name: 'See the offer' }))
        await expect(await page.findByRole('heading', { name: 'Sell your Hek hangar' })).toBeInTheDocument()
        await expect(await page.findByRole('button', { name: 'Sell 6 ships' })).toBeEnabled()
        await userEvent.click(page.getByRole('checkbox', { name: /Machariel/ }))
        await expect(await page.findByRole('button', { name: 'Sell 5 ships' })).toBeEnabled()
        await expect(page.getByText('68M')).toBeInTheDocument()
    },
}

export const ContractIt = {
    args: { hangar: sold_hangar },
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Contract it' }))
        const page = within(canvasElement.ownerDocument.body)
        await expect(await page.findByRole('heading', { name: 'Contract it to Vyra Kell' })).toBeInTheDocument()
        await expect(page.getByText('1 Drake, 4 Stabber')).toBeInTheDocument()
        await expect(page.getByText(/Waiting for your contract/)).toBeInTheDocument()
    },
}

export const Ready = {
    args: { hangar: ready_hangar },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Contract ready' })).toBeInTheDocument()
    },
}

export const NoOffer = {
    args: { hangar: plain_hangar },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No offer yet')).toBeInTheDocument()
    },
}
