import { expect, within } from 'storybook/test'
import FleetParticipantsDone from '@components/blocks/FleetParticipantsDone.astro'
import { participants } from '../../../fixtures/features/after_action'

export default {
    title: 'Features/Fleets/FleetParticipantsDone',
    component: FleetParticipantsDone,
    parameters: {
        docs: {
            description: {
                component: 'Who flew in a finished fleet: ships and what was lost, roles, and every pilot along the fleet’s time.',
            },
        },
    },
    argTypes: {
        participants: { control: 'object', description: 'The fleet\'s participants (FleetParticipants).' },
    },
    args: { participants },
}

type Play = { canvasElement: HTMLElement }

export const Default = {
    play: async ({ canvasElement }: Play) => {
        const canvas = within(canvasElement)
        await expect(canvas.getByRole('heading', { name: '3 pilots' })).toBeVisible()
        await expect(canvas.getByText('1 lost')).toBeVisible()
        await expect(canvas.getByText('Bubbles')).toBeVisible()
        await expect(canvas.getByRole('heading', { name: 'Who flew' })).toBeVisible()
        await expect(canvas.queryByRole('heading', { name: /never joined/i })).toBeNull()
    },
}

export const NobodyTracked = {
    args: { participants: { ...participants, people: 0, phases: [], roster: [], roles_flown: [], in_fleet: [] } },
    play: async ({ canvasElement }: Play) => {
        await expect(within(canvasElement).getByText('No pilots were tracked in this fleet.')).toBeVisible()
    },
}
