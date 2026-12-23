import { expect, within } from 'storybook/test'
import FleetLargestKills from '@components/blocks/FleetLargestKills.astro'
import { fleet_kills } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetLargestKills',
    component: FleetLargestKills,
    parameters: {
        docs: {
            description: {
                component: 'The most expensive ships the fleet killed, four at most.',
            },
        },
    },
    argTypes: {
        fleet_kills: { control: 'object', description: 'The fleet\'s killmails (FleetKills).' },
    },
    args: { fleet_kills },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('Maelstrom')).toBeVisible()
        // Four at most, and never our own loss.
        await expect(within(canvasElement).queryByText('Rifter')).toBeNull()
        await expect(within(canvasElement).queryByText('Guardian')).toBeNull()
    },
}

export const OneKill = {
    args: { fleet_kills: { ...fleet_kills, killmails: fleet_kills.killmails.slice(0, 1) } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getAllByRole('listitem')).toHaveLength(1)
    },
}
