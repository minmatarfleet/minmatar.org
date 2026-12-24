import { expect, within } from 'storybook/test'
import ShipOrderWork from '@components/blocks/ship_orders/ShipOrderWork.astro'
import { contract_up, to_buy, to_contract, to_send, wrong_price } from '../../../fixtures/features/ship-orders'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/ShipOrderWork',
    component: ShipOrderWork,
    parameters: {
        docs: { description: { component: 'Ship orders › Supply: an order the pilot supplies, in three steps with only the current one open.' } },
    },
    argTypes: {
        order: { control: 'object', description: '`SupplyOrder`.' },
        url: { control: 'text', description: 'The Supply partial.' },
    },
    args: { order: to_buy, url: '/partials/ship_orders_supply_component/' },
}

export const Buy = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Open fitting order' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Mark as sent' })).toBeNull()
    },
}

export const SendInTwoContracts = {
    args: { order: to_send },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Too much for one freight contract. Make 2, each with:')).toBeVisible()
        await expect(canvas.getByRole('link', { name: 'Open freight calculator' })).toHaveAttribute('href', expect.stringContaining('m3=161850'))
    },
}

export const Contract = {
    args: { order: to_contract },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Copy price' })).toBeVisible()
    },
}

export const WrongPrice = {
    args: { order: wrong_price },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('Your contract asks 3,000,000,000 ISK. The price is 2,723,000,000 ISK.')).toBeVisible()
    },
}

export const WaitingForTheBuyer = {
    args: { order: contract_up },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/^Mara Oske has until/)).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Give this order back' })).toBeNull()
    },
}
