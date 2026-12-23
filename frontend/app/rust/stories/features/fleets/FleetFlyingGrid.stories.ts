import { expect, userEvent, waitFor, within } from 'storybook/test'
import FleetFlyingGrid from '@components/blocks/FleetFlyingGrid.astro'
import { coming_with_three, not_answered_with_three } from '../../../fixtures/features/fleets'

type PlayArgs = { canvasElement: HTMLElement }

export default {
    title: 'Features/Fleets/FleetFlyingGrid',
    component: FleetFlyingGrid,
    parameters: { docs: { description: { component: 'Who\'s flying what?, for a pilot with several characters: a row each, a column per role. One press puts a character in the ship they last flew in that role, another takes them off, and Everyone does it for all. A character\'s ship opens the role\'s other ships.' } } },
    argTypes: {
        view: { control: 'object', description: 'The fleet\'s ships, who is coming in them and what the viewer brings (`FleetShipsView`).' },
    },
    args: { view: coming_with_three },
}

export const ThreeCharacters = {
    play: async ({ canvasElement }: PlayArgs) => {
        const canvas = within(canvasElement)
        const row = within(canvas.getByRole('group', { name: 'Arda Vell' }))
        const [damage, repair] = row.getAllByRole('button', { name: /Arda Vell/ })
        await expect(damage).toHaveAttribute('aria-pressed', 'true')
        await expect(canvas.getByRole('button', { name: 'Save 3 characters' })).toBeDisabled()
        await userEvent.click(repair)
        await waitFor(() => expect(repair).toHaveAttribute('aria-pressed', 'true'))
        await expect(canvas.getByRole('button', { name: 'Save 3 characters' })).toBeEnabled()
        await userEvent.click(repair)
        await expect(canvas.getByRole('button', { name: 'Save 2 characters' })).toBeEnabled()
    },
}

/** Not signed up: the last fleet's ships are filled in, ready to save. */
export const NotAnswered = {
    args: { view: not_answered_with_three },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(within(canvasElement).getByRole('button', { name: 'Save 3 characters' })).toBeEnabled()
    },
}
