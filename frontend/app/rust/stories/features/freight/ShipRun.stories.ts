import { expect, within } from 'storybook/test'
import ShipRun from '@components/blocks/freight/ShipRun.astro'
import { TODAY, run_delivering, run_empty, run_loading, run_waiting } from '../../../fixtures/features/freight-ships'

type Ctx = { canvasElement: HTMLElement }

const url = '/partials/freight_ships_component/'

export default {
    title: 'Features/Freight/ShipRun',
    component: ShipRun,
    parameters: {
        docs: {
            description: {
                component: 'A hauler’s run: the offer being checked, loading, then the contracts to send back.',
            },
        },
    },
    argTypes: {
        run: { control: 'object', description: '`ShipRun`.' },
        url: { control: 'text', description: 'The Ships partial.' },
        today: { control: 'text', description: 'The EVE day.' },
    },
    args: { run: run_loading, url, today: TODAY },
}

export const Loading = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Don’t accept')).toBeVisible()
        await expect(canvas.getByText('The contract holds Rifter. Eirik booked Hurricane.')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'I’m in Huola' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Cancel run' })).toBeNull()
    },
}

export const OfferWaiting = {
    args: { run: run_waiting },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Cancel offer' })).toBeVisible()
    },
}

export const NoPilotsYet = {
    args: { run: run_empty },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Cancel run' })).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'I’m in Huola' })).toBeNull()
    },
}

export const Delivering = {
    args: { run: run_delivering },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('1 of 3 pilots have their ships')).toBeVisible()
        await expect(canvas.getByText('Named “Bryn Solvei - Huola”')).toBeVisible()
        await expect(canvas.getByText('20,000,000 ISK')).toBeVisible()
    },
}
