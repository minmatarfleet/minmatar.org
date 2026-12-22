import { expect, within } from 'storybook/test'
import FleetFlying from '@components/blocks/FleetFlying.astro'
import { coming_with_one, fleet_ships_view } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetFlying',
    component: FleetFlying,
    parameters: { docs: { description: { component: 'What are you flying?, for a pilot with one character on the fleet: every ship as a tile with its role, SRP and whether it is in their hangar. Something else opens the full picker; Bring another character opens FleetFlyingGrid.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
    },
    args: { view: coming_with_one },
}

export const OneCharacter = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('radio', { name: /Hurricane/ })).toBeChecked()
        await expect(canvas.queryByRole('radio', { name: /Exequror/ })).toBeNull()
        await expect(canvas.queryByRole('button', { name: 'Bring another character' })).toBeNull()
    },
}

/** Not signed up: the ship I'm coming would pick is chosen. */
export const NotAnswered = {
    args: { view: fleet_ships_view },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('radio', { name: /Hurricane/ })).toBeChecked()
    },
}
