import { expect, within } from 'storybook/test'
import ShipOrderCard from '@components/blocks/ship_orders/ShipOrderCard.astro'
import { buying, ordered, ready, TODAY } from '../../../fixtures/features/ship-orders'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/ShipOrderCard',
    component: ShipOrderCard,
    parameters: {
        docs: { description: { component: 'Ship orders › Your orders: one order, its steps, then the contract to accept.' } },
    },
    argTypes: {
        order: { control: 'object', description: '`MyShipOrder`.' },
        url: { control: 'text', description: 'The Your orders partial.' },
        today: { control: 'text', description: 'The EVE day, for "Today".' },
        told: { control: 'text', description: 'What opening the contract in EVE came to.' },
    },
    args: { order: ordered, url: '/partials/ship_orders_yours_component/', today: TODAY },
}

export const Ordered = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '12 ships to Amamake' })).toBeVisible()
        await expect(canvas.getByText('Today')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Cancel order' })).toBeVisible()
    },
}

export const BuyingParts = {
    args: { order: buying },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).queryByRole('button', { name: 'Cancel order' })).toBeNull()
    },
}

export const Ready = {
    args: { order: ready, told: 'Opened in your EVE client.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Contract from Kara Voss')).toBeVisible()
        await expect(canvas.getByText(/^Missing from the contract/)).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Open in EVE' })).toBeEnabled()
    },
}
