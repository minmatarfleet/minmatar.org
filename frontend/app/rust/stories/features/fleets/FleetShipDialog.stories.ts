import { expect, within } from 'storybook/test'
import FleetShipDialog from '@components/blocks/FleetShipDialog.astro'
import { coming_with_one, fleet_ships_composition, fleet_ships_managed, fleet_ships_view } from '../../../fixtures/features/fleets'

const ship = { entry: fleet_ships_composition[0], title: 'Hurricane', count: 12, target: 30 }

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetShipDialog',
    component: FleetShipDialog,
    parameters: { docs: { description: { component: 'One of the fleet\'s ships, in the page\'s modal: how many are coming, what SRP pays, whether the viewer has one, stock at staging, and Fly this. The FC also gets Refit, and Remove on a ship they added.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
        ship: { control: 'object', description: 'The ship, from `role_cards`.' },
        refits: { control: 'object', description: 'The refits the FC asked for on this ship.' },
        supply: { control: 'object', description: 'Contracts and market stock at staging; null when unknown.' },
    },
    args: { view: fleet_ships_view, ship, refits: [], supply: null },
}

export const Pilot = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Hurricane' })).toBeVisible()
        await expect(canvas.getByText('12 of 30')).toBeVisible()
        await expect(canvas.getByText('90M ISK')).toBeVisible()
        await expect(canvas.getByText('Amamake')).toBeVisible()
        await expect(canvas.getByRole('button', { name: 'Fly this' })).toBeEnabled()
        await expect(canvas.queryByRole('button', { name: 'Refit' })).toBeNull()
    },
}

export const AlreadyFlyingIt = {
    args: { view: coming_with_one },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('button', { name: 'Fly this' })).toBeNull()
    },
}

export const FleetCommander = {
    args: { view: fleet_ships_managed },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('button', { name: 'Refit' })).toBeVisible()
    },
}
