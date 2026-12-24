import { expect, userEvent, waitFor, within } from 'storybook/test'
import ShipHaulers from '@components/blocks/freight/ShipHaulers.astro'
import { hauling_nothing, hauling_overview, hauling_removed } from '../../../fixtures/features/freight-ships'

type Ctx = { canvasElement: HTMLElement }

export default {
    title: 'Features/Freight/ShipHaulers',
    component: ShipHaulers,
    parameters: {
        docs: {
            description: {
                component: '“Ship haulers” in Freight settings: offers to check, haulers with their limits, and the limits and fee.',
            },
        },
    },
    argTypes: {
        overview: { control: 'object', description: '`ShipHaulingOverview`.' },
        url: { control: 'text', description: 'The settings partial.' },
        error: { control: 'text', description: 'Why the last change failed.' },
    },
    args: { overview: hauling_overview, url: '/partials/freight_ship_haulers_component/' },
}

export const Haulers = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('2 days late')).toBeVisible()
        await userEvent.click(canvas.getByText('Maeve Kestrel'))
        await waitFor(() => expect(canvas.getAllByRole('textbox', { name: 'Can carry up to' })[0]).toHaveValue('4B'))
        await waitFor(() => expect(canvas.getAllByRole('button', { name: 'Remove hauler' })[0]).toBeVisible())
    },
}

export const CheckAnOffer = {
    play: async ({ canvasElement }: Ctx) => {
        await userEvent.click(within(canvasElement).getByRole('button', { name: 'Check Halla Brekk' }))
        const dialog = within(await within(document.body).findByRole('dialog'))
        await waitFor(() => expect(dialog.getByText('Nidhoggur, Naglfar')).toBeVisible())
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Approve' })).toBeVisible())
        await waitFor(() => expect(dialog.getByRole('button', { name: 'Decline' })).toBeVisible())
    },
}

export const RemovedWithShipsOnBoard = {
    args: { overview: hauling_removed },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.click(canvas.getByText('Torvald Enn'))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'End Bryn Solvei’s haul' })).toBeVisible())
        await expect(canvas.queryByRole('button', { name: 'Remove hauler' })).toBeNull()
    },
}

export const NothingYet = {
    args: { overview: hauling_nothing },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No offers to check')).toBeVisible()
        await expect(within(canvasElement).getByText('No haulers yet')).toBeVisible()
    },
}

export const BadAmount = {
    args: { error: 'Write amounts like 2B or 500M.' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('alert')).toHaveTextContent('Write amounts like 2B or 500M.')
    },
}
