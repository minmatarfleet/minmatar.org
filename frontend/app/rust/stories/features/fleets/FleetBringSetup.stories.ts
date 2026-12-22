import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetBringSetup from '@components/blocks/FleetBringSetup.astro'
import { fleet_ships_managed, hurricane_doctrine, muninn_doctrine } from '../../../fixtures/features/fleets'

const wanted = [
    { field: 'ship_24702', name: 'Hurricane', ship_id: 24702, count: 30 },
    { field: 'ship_11978', name: 'Scimitar', ship_id: 11978, count: 6 },
]

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetBringSetup',
    component: FleetBringSetup,
    parameters: { docs: { description: { component: 'What to bring, for the FC: the doctrine and how many of each ship. Another doctrine reloads the list before anything is saved. Add a ship saves the counts, then opens the ship picker.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
        doctrines: { control: 'object', description: 'The doctrines to pick from.' },
        doctrine_id: { control: 'number', description: 'The doctrine shown, saved or not; null for none.' },
        wanted: { control: 'object', description: 'A row per ship (`WantedShip[]`) with the count asked for.' },
    },
    args: { view: fleet_ships_managed, doctrines: [hurricane_doctrine, muninn_doctrine], doctrine_id: hurricane_doctrine.id, wanted },
}

export const TwoShips = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const count = canvas.getByRole('spinbutton', { name: /Scimitar/ })
        await expect(count).toHaveValue(6)
        await userEvent.click(canvas.getByRole('button', { name: /more Scimitar/i }))
        await waitFor(() => expect(count).toHaveValue(7))
        // Enter in a number field presses the first submit button: it has to be Save.
        await expect(canvasElement.querySelector('button[type="submit"]')).toHaveTextContent('Save')
    },
}

export const NoShips = {
    args: { doctrine_id: null, wanted: [] },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('spinbutton')).toBeNull()
    },
}
