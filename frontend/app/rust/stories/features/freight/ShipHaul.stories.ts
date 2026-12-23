import { expect, within } from 'storybook/test'
import ShipHaul from '@components/blocks/freight/ShipHaul.astro'
import { TODAY, booked, booked_arrived, booked_late, booked_moving, booked_wrong_price } from '../../../fixtures/features/freight-ships'

type Ctx = { canvasElement: HTMLElement }

const url = '/partials/freight_ships_component/'

export default {
    title: 'Features/Freight/ShipHaul',
    component: ShipHaul,
    parameters: {
        docs: {
            description: {
                component: 'One booking on the Ships tab: what to do next, the contract to copy and where the ships are.',
            },
        },
    },
    argTypes: {
        booking: { control: 'object', description: '`MyShipBooking`.' },
        url: { control: 'text', description: 'The Ships partial.' },
        today: { control: 'text', description: 'The EVE day.' },
    },
    args: { booking: booked, url, today: TODAY },
}

export const SendYourContract = {
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Send your contract' })).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Show the contract' })).toBeVisible()
    },
}

export const WrongPrice = {
    args: { booking: booked_wrong_price },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('The contract asks 5,000,000 ISK. It should ask 0.')).toBeVisible()
    },
}

export const OnTheWay = {
    args: { booking: booked_moving },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Your ships to Huola' })).toBeVisible()
    },
}

export const Late = {
    args: { booking: booked_late, today: '2027-01-01' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Your ships are 2 days late' })).toBeVisible()
        await expect(within(canvasElement).getByRole('button', { name: 'Get help' })).toBeVisible()
    },
}

export const Arrived = {
    args: { booking: booked_arrived },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByRole('heading', { name: 'Your ships are in Huola' })).toBeVisible()
    },
}
