import { expect, userEvent, waitFor, within } from 'storybook/test'
import FittingOverview from '@components/blocks/FittingOverview.astro'
import type { PlayArgs } from './_helpers'
import { hull_pilots } from '../../../fixtures/features/ships'

const fitting = {
    id: 1, name: '[FL33T] Pointrunner Vexor', ship_id: 626, style: 'battlefield_points',
    tags: ['new_player_friendly', 'fleet_composition', 'battlefield_points'],
    description: 'Basic cruiser capable of running battlefield points.\n\n**Refits**\n\n- **Drone Damage Amplifier** for a Capacitor Power Relay if your capacitor skills are low.',
}

export default {
    title: 'Features/Ships/FittingOverview',
    component: FittingOverview,
    parameters: { docs: { description: { component: 'The first tab of an opened fit: the first paragraph of its description with the rest behind “Read more”, links to fits tagged the same, and who flies it.' } } },
    argTypes: {
        fitting: { control: 'object', description: 'The fitting. Its description is Markdown.' },
        pilots: { control: 'object', description: 'The pilots (`HullPilot[]`), or null when the viewer may not see them.' },
    },
    args: { fitting, pilots: hull_pilots },
}

export const Overview = {
    play: async ({ canvasElement }: PlayArgs) => {
        const view = within(canvasElement)
        await expect(view.getByText(/Capacitor Power Relay/)).not.toBeVisible()
        await userEvent.click(view.getByRole('button', { name: 'Read more' }))
        await waitFor(() => expect(view.getByText(/Capacitor Power Relay/)).toBeVisible())
        await waitFor(() => expect(view.getByRole('button', { name: 'Read less' })).toHaveAttribute('aria-expanded', 'true'))
        await expect(view.getAllByRole('link').map((link) => link.textContent)).toEqual(['Battlefield points', 'Fleets', 'New player friendly'])
    },
}

export const Bare = {
    name: 'No description, no tags, signed out',
    args: { fitting: { ...fitting, description: '', tags: [] }, pilots: null },
    play: async ({ canvasElement }: PlayArgs) => {
        await expect(canvasElement.querySelector('.fitting-overview')?.childElementCount).toBe(0)
    },
}
