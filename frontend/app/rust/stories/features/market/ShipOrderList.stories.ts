import { expect, userEvent, within } from 'storybook/test'
import ShipOrderList from '@components/blocks/ship_orders/ShipOrderList.astro'
import { open_order, second_order } from '../../../fixtures/features/ship-orders'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/ShipOrderList',
    component: ShipOrderList,
    parameters: {
        docs: { description: { component: 'Ship orders › Supply: open orders. A row opens to the ships, the costs and "Take this order".' } },
    },
    argTypes: {
        orders: { control: 'object', description: '`SupplyOrder[]`.' },
        url: { control: 'text', description: 'The Supply partial.' },
        titled: { control: 'boolean', description: 'A heading, for when the pilot’s own orders stand above.' },
    },
    args: { orders: [open_order, second_order], url: '/partials/ship_orders_supply_component/' },
}

export const Open = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getAllByRole('button', { name: 'Take this order' })).toHaveLength(1)
        await userEvent.click(canvas.getAllByText('Huola')[0])
        await expect(canvas.getAllByRole('button', { name: 'Take this order' })).toHaveLength(2)
    },
}

export const Titled = { args: { titled: true } }
