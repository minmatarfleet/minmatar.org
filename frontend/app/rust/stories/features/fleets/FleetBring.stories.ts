import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetBring from '@components/blocks/FleetBring.astro'
import { coming_with_one, fleet_ships_managed, fleet_ships_view } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetBring',
    component: FleetBring,
    parameters: { docs: { description: { component: 'Pick your role: a card for each of the doctrine\'s roles with how many are coming of how many asked for. Pressing one shows its ships, and a ship opens FleetShipDialog. The heading is Roles once the viewer is coming. The scenarios show a pilot, one who is coming, and the FC, who gets Change ships.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
    },
    args: { view: fleet_ships_view },
}

export const PickYourRole = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Pick your role' })).toBeVisible()
        const damage = canvas.getByRole('button', { name: /Damage 12 of 30/ })
        await expect(canvas.queryByRole('list', { name: 'Damage' })).toBeNull()
        await userEvent.click(damage)
        await waitFor(() => expect(damage).toHaveAttribute('aria-expanded', 'true'))
        await waitFor(() => expect(within(canvas.getByRole('list', { name: 'Damage' })).getByText('Hurricane')).toBeVisible())
        await expect(canvas.queryByRole('button', { name: 'Change ships' })).toBeNull()
    },
}

export const Coming = {
    args: { view: coming_with_one },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Roles' })).toBeVisible()
    },
}

export const FleetCommander = {
    args: { view: fleet_ships_managed },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Change ships' })).toBeVisible()
    },
}
