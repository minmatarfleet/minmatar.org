import { expect, within } from 'storybook/test'
import FleetComing from '@components/blocks/FleetComing.astro'
import { coming_before_ships, coming_with_one, coming_with_three, pick_another_ship, fleet_ships_view } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetComing',
    component: FleetComing,
    parameters: { docs: { description: { component: 'What the viewer brings, under the fleet\'s facts once they pressed I\'m coming: the ship with its art for one character, a tile each for several, or a promise of a message while the FC hasn\'t picked ships. Picking or changing the ship is the button beside the title (FleetComingAction). When the fleet switches between Navy and Open and their ship is gone, it asks for another and says why. The scenarios show each of those and a pilot who hasn\'t answered (nothing).' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
    },
    args: { view: coming_with_one },
}

export const OneCharacter = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: "You're coming" })).toBeVisible()
        await expect(canvas.getByText('Hurricane')).toBeVisible()
        await expect(canvas.getByText('Valid for reimbursement')).toBeVisible()
        await expect(canvas.getByText('In your hangar in Amamake')).toBeVisible()
        await expect(canvas.getByRole('button', { name: "I can't make it" }).getAttribute('hx-post')).toContain('action=cant_make_it')
    },
}

export const SeveralCharacters = {
    args: { view: coming_with_three },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: "You're coming with 3 characters" })).toBeVisible()
        await expect(canvas.getByText('Same as your last Hurricane Brawl fleet')).toBeVisible()
        await expect(canvas.getAllByRole('listitem')).toHaveLength(3)
    },
}

export const NoShipsYet = {
    args: { view: coming_before_ships },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText(/hasn't picked ships yet/)).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Change ship' })).toBeNull()
    },
}

export const ShipsJustPicked = {
    args: { view: { ...coming_before_ships, composition: fleet_ships_view.composition } },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByText('Now pick your ship.')).toBeVisible()
        await expect(canvas.queryByRole('button', { name: 'Pick your ship' })).toBeNull()
        await expect(canvas.queryByText(/hasn't picked ships yet/)).toBeNull()
    },
}

export const NotAnswered = {
    args: { view: fleet_ships_view },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.queryByRole('heading')).toBeNull()
    },
}

export const PickAnotherShip = {
    args: { view: pick_another_ship },
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: 'Pick another ship' })).toBeVisible()
        await expect(canvas.getByText('This fleet switched to Open.')).toBeVisible()
        await expect(canvas.getByRole('button', { name: "I can't make it" })).toBeVisible()
    },
}
