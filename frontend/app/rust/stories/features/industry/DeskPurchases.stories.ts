import { expect, within } from 'storybook/test'
import DeskPurchases from '@components/blocks/loyalty/DeskPurchases.astro'
import { loyalty_purchase } from '../../../fixtures/features/industry'

type Ctx = { canvasElement: HTMLElement }

const blueprints = {
    ...loyalty_purchase,
    id: 4183,
    reference: 'LP 4183',
    status: 'isk_received',
    delivery: 'blueprints',
    quantity: 236_000,
    total_isk: 231_720_000,
    send_to_name: 'Tovi Karsk',
    items: [
        { type_id: 17732, name: 'Tempest Fleet Issue', quantity: 2, lp_cost: 100_000 },
        { type_id: 17713, name: 'Stabber Fleet Issue', quantity: 2, lp_cost: 18_000 },
    ],
}

export default {
    title: 'Features/Industry/DeskPurchases',
    component: DeskPurchases,
    parameters: { docs: { description: { component: 'The LP desk\'s orders from buyers (`/industry/loyalty/desk/`), each with the LP team\'s next step. Each step past taking the order asks first. "Can\'t fill it" is offered until the ISK arrives, "ISK sent back" after.' } } },
    argTypes: {
        purchases: { control: 'object', description: 'Open orders, oldest first.' },
        error: { control: 'text', description: 'Why the last press didn\'t work.' },
    },
    args: { purchases: [{ ...loyalty_purchase, id: 4181, reference: 'LP 4181', status: 'answering', contract_to: '' }, loyalty_purchase, blueprints] },
}

export const Orders = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Take the order' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'ISK received' })).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Blueprints sent' })).toBeVisible()
        await expect(canvas.getAllByRole('button', { name: "Can't fill it" })).toHaveLength(2)
        await expect(canvas.getByRole('button', { name: 'ISK sent back' })).toBeVisible()
    },
}

export const NoOne = {
    args: { purchases: [] },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No one is waiting to buy.')).toBeVisible()
    },
}
