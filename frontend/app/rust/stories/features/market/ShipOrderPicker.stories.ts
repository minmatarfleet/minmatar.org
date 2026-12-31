import { expect, userEvent, waitFor, within } from 'storybook/test'
import ShipOrderPicker from '@components/blocks/ship_orders/ShipOrderPicker.astro'
import { catalog, no_contract_access } from '../../../fixtures/features/ship-orders'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Market/ShipOrderPicker',
    component: ShipOrderPicker,
    parameters: {
        docs: { description: { component: 'Ship orders › Order: pick doctrine ships for a place, beside the total.' } },
    },
    argTypes: {
        catalog: { control: 'object', description: '`ShipOrderCatalog`: the places, and every fit with its price at the chosen one.' },
        picks: { control: 'object', description: 'Fitting id → how many, kept when the place changes.' },
        doctrine_id: { control: 'number', description: 'The doctrine the pilot was on, kept when the place changes.' },
        error: { control: 'text', description: 'Why the last order was refused.' },
        url: { control: 'text', description: 'The Order partial.' },
    },
    args: { catalog, url: '/partials/ship_orders_order_component/' },
}

export const Pick = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(await canvas.findByRole('button', { name: 'Add 10mn Exequror' }))
        await waitFor(() => expect(canvas.getByText('Add about 4 × 10mn Exequror.')).toBeVisible())
        await expect(await canvas.findByRole('button', { name: 'Order 1 ship' })).toBeDisabled()
        await userEvent.click(await canvas.findByRole('button', { name: 'Add Torpedo Typhoon' }))
        await userEvent.click(await canvas.findByRole('button', { name: 'One Torpedo Typhoon more' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Order 3 ships' })).toBeEnabled())
        await expect(canvas.getByText('695,000,000 ISK')).toBeVisible()
        await userEvent.click(await canvas.findByRole('button', { name: 'One 10mn Exequror less' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Order 2 ships' })).toBeEnabled())
    },
}

export const Search = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: 'Add Arty Rifter' })).toBeNull()
        const search = canvas.getByRole('searchbox', { name: 'Search all fits' })
        await userEvent.type(search, 'rifter')
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Add Arty Rifter' })).toBeVisible())
        await userEvent.type(search, 'x')
        await waitFor(() => expect(canvas.getByText('No fit with this name')).toBeVisible())
    },
}

export const Refused = {
    args: { picks: { 11: 5, 12: 3 }, error: 'The price is now 2,600,000,000 ISK. Check it and order again.' },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('alert')).toBeVisible()
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Order 8 ships' })).toBeEnabled())
    },
}

export const FullOrder = {
    args: { picks: { 14: 50 }, doctrine_id: 2 },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await waitFor(() => expect(canvas.getByText('At most 50 ships in one order.')).toBeVisible())
        await expect(await canvas.findByRole('button', { name: 'Add Arty Rifter' })).toBeDisabled()
    },
}

export const TooSmallToEverFill = {
    args: { catalog: { ...catalog, contract_isk: 100_000_000 }, picks: { 14: 1 } },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(within(canvasElement).getByText('Add bigger ships to fill a freight contract.')).toBeVisible())
    },
}

export const NoContractAccess = {
    args: { catalog: no_contract_access, picks: { 11: 5 } },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('link', { name: 'Give access' })).toBeVisible()
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Order 5 ships' })).toBeDisabled())
    },
}
