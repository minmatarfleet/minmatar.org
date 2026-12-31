import { expect, within } from 'storybook/test'
import FleetOutcome from '@components/blocks/FleetOutcome.astro'
import { outcome } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetOutcome',
    component: FleetOutcome,
    parameters: {
        docs: {
            description: {
                component: 'What a finished fleet destroyed and lost, in ISK and ships, and its ISK efficiency (hidden on phones).',
            },
        },
    },
    argTypes: {
        kills: { control: 'object', description: 'The fleet\'s totals (FleetKills).' },
    },
    args: { kills: outcome },
}

type Play = { canvasElement: HTMLElement }

export const Won = {
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('24.1B ISK')).toBeVisible()
        await expect(within(canvasElement).getByText('61 ships · 12 pods')).toBeVisible()
    },
}

/** One loss and nothing killed: pods count towards ISK, not ships. */
export const OnlyAPod = {
    args: { kills: { isk_destroyed: 0, isk_lost: 40e6, ships_destroyed: 0, ships_lost: 0, pods_destroyed: 0, pods_lost: 1 } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('0%')).toBeInTheDocument()
    },
}
