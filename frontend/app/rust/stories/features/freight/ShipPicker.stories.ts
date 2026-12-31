import { expect, userEvent, waitFor, within } from 'storybook/test'
import ShipPicker from '@components/blocks/freight/ShipPicker.astro'
import { no_room, no_ships, nobody_heading, picking, waiting_for_hauler } from '../../../fixtures/features/freight-ships'

type Ctx = { canvasElement: HTMLElement }

const url = '/partials/freight_ships_component/'

export default {
    title: 'Features/Freight/ShipPicker',
    component: ShipPicker,
    parameters: {
        docs: {
            description: {
                component: 'Freight › Ships: pick ships, then a hauler with room for them.',
            },
        },
    },
    argTypes: {
        state: { control: 'object', description: '`ShipsState`.' },
        url: { control: 'text', description: 'The Ships partial.' },
    },
    args: { state: picking, url },
}

export const Pick = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Book this haul' })).toBeDisabled()
        await userEvent.click(canvas.getByRole('checkbox', { name: /Bhaalgorn/ }))
        await waitFor(() => expect(canvas.getAllByText('24,300,000')[0]).toBeVisible())
        await waitFor(() => expect(canvas.getByRole('radio', { name: /Maeve Kestrel/ })).toBeChecked())
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Book this haul' })).toBeEnabled())
        await expect(canvas.queryByRole('checkbox', { name: /Megathron/ })).toBeNull()
        await userEvent.click(canvas.getByRole('button', { name: 'Show all 8' }))
        await expect(await canvas.findByRole('checkbox', { name: /Megathron/ })).toBeInTheDocument()
    },
}

export const TooMuchForAnyone = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        for (const name of [/Bhaalgorn/, /Machariel/, /Vindicator/])
            await userEvent.click(canvas.getByRole('checkbox', { name }))
        // Alpine updates each part a tick after the click, not all at once.
        await waitFor(() => expect(canvas.getByText('No hauler can take 3.09B ISK.')).toBeVisible())
        await waitFor(() => expect(canvas.getByText('Maeve has room for 2.6B ISK.')).toBeVisible())
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Book this haul' })).toBeDisabled())
        await userEvent.click(await canvas.findByRole('button', { name: 'Send only the Bhaalgorn, Machariel' }))
        await waitFor(() => expect(canvas.getByRole('button', { name: 'Book this haul' })).toBeEnabled())
    },
}

export const OtherRoute = {
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await userEvent.selectOptions(canvas.getByRole('combobox', { name: 'Route' }), 'Huola → Amamake')
        await waitFor(() => expect(canvas.getByText('Nobody is heading to Amamake yet')).toBeVisible())
        // Alpine hides the ship a tick after the route's text shows.
        await waitFor(() => expect(canvas.queryByRole('checkbox', { name: /Bhaalgorn/ })).toBeNull())
        await waitFor(() => expect(canvas.getByRole('checkbox', { name: /Hurricane/ })).toBeInTheDocument())
    },
}

export const NobodyHeadingThere = {
    args: { state: nobody_heading },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(within(canvasElement).getByRole('button', { name: 'Tell me when someone is' })).toBeEnabled())
    },
}

export const WaitingForAHauler = {
    args: { state: waiting_for_hauler },
    play: async ({ canvasElement }: Ctx) => {
        await waitFor(() => expect(within(canvasElement).getByRole('button', { name: 'We’ll message you' })).toBeDisabled())
    },
}

export const NoRoom = {
    args: { state: no_room },
    play: async ({ canvasElement }: Ctx) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('No room right now')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Tell me when there’s room' })).toBeEnabled()
    },
}

export const NoShipsHere = {
    args: { state: no_ships },
    play: async ({ canvasElement }: Ctx) => {
        await expect(within(canvasElement).getByText('No doctrine ships here to move')).toBeVisible()
    },
}
